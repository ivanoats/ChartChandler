"""Operator-started, zero-dollar local critique of one sealed synthetic assignment."""
import argparse
from contextlib import contextmanager
import fcntl
from importlib.metadata import version
import json
import math
import os
import re
from pathlib import Path
from secrets import token_hex
from time import monotonic

from chart_chandler import agents, contracts, hashing
from chart_chandler.agents import holdout_wire, local_trials, local_vision, models
from chart_chandler.intake import request
from chart_chandler.agents.local_trials import _refuse_ci, _write
from chart_chandler.agents.local_vision import _publish, _recover, _response, revision
from chart_chandler.agents.models import Ollama
from chart_chandler.contracts import canonical, digest, digest_bytes
from chart_chandler.evaluate import holdout_score

if __package__:
    from scripts import critic_holdout as screen
else:
    import critic_holdout as screen


def _packets(replay):
    packets = []
    for side in ("A", "B"):
        for folder in sorted((replay / side).iterdir()):
            packet = screen.read(folder / "question.json")
            if not isinstance(packet.get("id"), str) or not re.fullmatch("[0-9a-f]{24}", packet["id"]):
                raise ValueError("Invalid sheet identifier")
            wire = holdout_wire.wire(packet["request"])
            packets.append(((folder / "map.png").read_bytes(), packet, wire))
    return packets


def _terms(root, pin, mode, model, nonce, packets):
    if (model.keys() != {"provider", "name", "revision", "runtime_sha256"} or model["provider"] != "ollama"
            or "cloud" in model["name"].lower()
            or not re.fullmatch(r"[a-z0-9][a-z0-9._-]*:[a-z0-9][a-z0-9._-]*", model["name"])
            or not all(re.fullmatch(r"[a-f0-9]{64}", model[k]) for k in ("revision", "runtime_sha256"))):
        raise ValueError("Expected a pinned local Ollama model")
    questions = [dict(packet=p["sha256"], wire=digest(w)) for _, p, w in packets]
    return dict(version="blind-critic-2", runtime_sha256=_runtime_sha256(), trial=nonce,
                folder_sha256=digest(str(root.resolve())), assignment_sha256=pin,
                mode=mode, model=model, role="critic", maps=len(packets),
                questions_sha256=digest(questions), max_cost_usd_per_job=0, max_calls_per_job=1,
                max_calls=len(packets), repairs=0, publication=False, synthetic_only=True,
                transport_sha256=digest_bytes(Path(models.__file__).read_bytes()),
                protocol_sha256=digest_bytes(Path(holdout_wire.__file__).read_bytes()))


def prepare(root, dataset, pin, model):
    """Check local manifest files and reproduce the entire assignment without a provider request."""
    if root.resolve().is_relative_to(dataset.resolve()) or "cloud" in model.lower():
        raise ValueError("Choose an installed local model and separate trial folder")
    installed, runtime = revision(model)
    identity = dict(provider="ollama", name=model, revision=installed, runtime_sha256=runtime)
    with screen.replay_assignment(dataset, pin) as (replay, manifest):
        proposal = _terms(root, pin, manifest["mode"], identity, token_hex(16), _packets(replay))
    with screen.fresh_folder(root) as stage:
        _publish(stage / "proposal.json", canonical(proposal))
    return proposal


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or unsafe {path.suffix} record")
    value = screen.read(path)
    if not isinstance(value, dict) or canonical(value) != path.read_bytes():
        raise ValueError("Changed capture record")
    return value


@contextmanager
def _trial(root, dataset, expected, *, scoring=False):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Use the original trial folder")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Trial is busy in another process") from exc
        proposal = _read(root / "proposal.json")
        if digest(proposal) != expected:
            raise ValueError("Confirm the exact trial proposal")
        pin = proposal["assignment_sha256"]
        with screen.replay_assignment(dataset, pin) as (replay, manifest):
            packets = _packets(replay)
            current = _terms(root, pin, manifest["mode"], proposal["model"], proposal["trial"], packets)
            if digest(current) != expected:
                raise ValueError("Trial location, runtime, transport or questions changed")
            key = screen.read(replay / "private/key.json") if scoring else None
        # The temporary answer key and paired files are gone before any model access.
        yield proposal, packets, key
    finally:
        os.close(fd)


def _runtime_sha256():
    """Bind supporting code at proposal time, including offline decode."""
    modules = (agents, contracts, hashing, request, local_trials, local_vision)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return digest([version("jsonschema"), *(digest_bytes(path.read_bytes()) for path in files)])


def _consent(root, expected, reviewer):
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("A named software user must confirm the proposal")
    record = dict(proposal_sha256=expected, reviewer=reviewer, max_cost_usd_per_job=0)
    path = root / "consent.json"
    if not os.path.lexists(path):
        if any(p.suffix in {".call", ".response", ".failure"} for p in root.iterdir()):
            raise ValueError("Consent missing for an existing attempt")
        _publish(path, canonical(record))
    if canonical(_read(path)) != canonical(record):
        raise ValueError("Trial consent changed")
    return record


def _paths(root, packet):
    return root / (packet["id"] + ".call"), root / (packet["id"] + ".response")


def _receipt(consent, model, packet, wire):
    return dict(**model, consent_sha256=digest(consent), question_sha256=packet["sha256"],
                image_sha256=packet["image_sha256"], wire=wire)


def _validate_sequence(root, packets, times, consent):
    reserved = [p["id"] for _, p, _ in packets[:len(times)]]
    files = {p.stem for p in root.iterdir() if p.suffix in {".call", ".response", ".failure"}}
    if list(times) != reserved or files != set(reserved):
        raise ValueError("Unknown or out-of-order trial record")
    # Write the high-water mark before transport. A crash after reservation
    # but before updating this count can leave one extra unanswered call.
    path = root / "progress.json"
    if os.path.lexists(path):
        progress = screen.read(path) if path.is_file() and not path.is_symlink() else {}
        if not isinstance(progress, dict) or progress.get("consent_sha256") != digest(consent):
            raise ValueError("Mismatched capture progress")
        count = progress.get("reserved")
    else:
        count = 0
    unconfirmed = bool(reserved and times[reserved[-1]] is None)
    if type(count) is not int or not len(times) - int(unconfirmed) <= count <= len(times):
        raise ValueError("Missing or changed reservation history")


def _record_failure(call, receipt, error):
    # Never trust or echo arbitrary daemon text as an answer or diagnostic.
    if isinstance(error, TimeoutError) or isinstance(error.__cause__, OSError):
        category = "unavailable"
    else:
        category = "rejected"
    record = dict(receipt_sha256=digest(receipt), category=category)
    _publish(call.with_suffix(".failure"), canonical(dict(record, sha256=digest(record))))


def _failure(path, receipt):
    record = _read(path)
    checksum = record.pop("sha256", None)
    if (checksum != digest(record) or record.get("receipt_sha256") != digest(receipt)
            or record.get("category") not in ("unavailable", "rejected")):
        raise ValueError("Invalid failure record")
    return record["category"]


def _judgment(envelope, task):
    if (not isinstance(envelope, dict) or envelope.keys() != {"text", "complete"}
            or type(envelope["complete"]) is not bool or not isinstance(envelope["text"], str)):
        raise ValueError("Invalid capture envelope")
    try:
        answer = request.read_requirements(envelope["text"].encode()) if envelope["complete"] else None
    except ValueError:
        answer = None
    return holdout_wire.decode(answer, task)


def _scan(root, packets, consent, model):
    """Check the entire journal before resuming. A lost reply still consumes its reservation."""
    answers, times, failures = [], {}, {}
    for _, packet, wire in packets:
        call, response = _paths(root, packet)
        if not os.path.lexists(call):
            continue
        receipt = _receipt(consent, model, packet, wire)
        if canonical(_read(call)) != canonical(receipt):
            raise ValueError("Changed call reservation")
        times[packet["id"]] = None
        failure = call.with_suffix(".failure")
        if os.path.lexists(failure):
            if os.path.lexists(response):
                raise ValueError("Conflicting failure and response")
            failures[packet["id"]] = _failure(failure, receipt)
        elif os.path.lexists(response):
            identity, raw = _recover(call, response, receipt)
            seconds = identity.get("seconds")
            if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
                raise ValueError("Invalid call timing")
            times[packet["id"]] = seconds
            answer = _judgment(raw, packet["request"])
            answers.append(dict(id=packet["id"], sha256=packet["sha256"], **answer))
    _validate_sequence(root, packets, times, consent)
    activity = dict(planned=len(packets), reserved=len(times), answered=len(answers),
                    missing=len(times)-len(answers), pending=len(packets)-len(times),
                    cost_usd=0, seconds=times, failures=failures)
    return activity, answers


def _check_model(model):
    if revision(model["name"]) != (model["revision"], model["runtime_sha256"]):
        raise ValueError("Installed model changed")


def _permission(root, consent, model):
    _refuse_ci()
    if (digest(_read(root / "proposal.json")) != consent["proposal_sha256"]
            or digest(_read(root / "consent.json")) != digest(consent)):
        raise ValueError("Trial permission changed")
    _check_model(model)


class _LocalCritic(Ollama):
    def _decode(self, answer, complete):
        """Journal model text before interpreting it, including incomplete generations."""
        return dict(text=answer, complete=complete)

    def preflight(self, runtime_sha256):
        """Check the pinned weights and vision support before spending an attempt."""
        self.resume(dict(revision=runtime_sha256))
        self._check(monotonic() + 20, True)


def _capture(root, consent, model, slot, number):
    png, packet, wire = slot
    if digest_bytes(png) != packet["image_sha256"]:
        raise ValueError("Image changed before capture")
    _permission(root, consent, model)
    pins = model["revision"], model["runtime_sha256"]
    # New stateless client for each question. Never pass the set, list or case ID.
    client = _LocalCritic(model["name"])
    client.preflight(pins[1])
    _permission(root, consent, model)
    receipt = _receipt(consent, model, packet, wire)
    call, response = _paths(root, packet)
    _publish(call, canonical(receipt))
    _write(root / "progress.json", dict(reserved=number, consent_sha256=digest(consent)))
    start = monotonic()
    try:
        identity, raw = client.answer(wire, png, start + 120)
        seconds = monotonic() - start
        if (identity["provider"] != "ollama" or identity["name"] != model["name"]
                or identity["revision"] != pins[1] or revision(model["name"]) != pins):
            raise ValueError("Model changed during capture")
    except (ValueError, TimeoutError) as error:
        _record_failure(call, receipt, error)
        raise
    _publish(response, _response(receipt, dict(identity, seconds=seconds), raw))


def run(root, dataset, expected, reviewer, *, confirm=False, limit=None):
    """Reserve one turn at most per sheet. Return progress without correctness feedback."""
    _refuse_ci()
    if confirm is not True or (limit is not None and (type(limit) is not int or limit < 1)):
        raise ValueError("Explicit approval and a positive optional limit are required")
    with _trial(root, dataset, expected) as (proposal, packets, _):
        model = proposal["model"]
        _check_model(model)
        consent = _consent(root, expected, reviewer)
        activity, _ = _scan(root, packets, consent, model)
        previous = activity["reserved"]
        # Catch up a durable reservation whose counter write was interrupted
        # before another crash can strand a second uncounted reservation.
        if previous and activity["pending"]:
            _write(root / "progress.json", dict(reserved=previous, consent_sha256=digest(consent)))
        for number, slot in enumerate(packets[previous:][:limit], start=previous + 1):
            _capture(root, consent, model, slot, number)
        return _scan(root, packets, consent, model)[0]


def report(root, dataset, expected):
    """Replay the sealed answers offline only after both lists have been attempted."""
    with _trial(root, dataset, expected, scoring=True) as (proposal, packets, key):
        consent = _read(root / "consent.json")
        _consent(root, expected, consent.get("reviewer"))
        activity, answers = _scan(root, packets, consent, proposal["model"])
        if activity["pending"]:
            raise ValueError("Withhold feedback until both lists are finished")
        results = holdout_score.score(key, answers)
        return dict(version=screen.VERSION, mode=proposal["mode"], pin=proposal["assignment_sha256"],
                    proposal_sha256=expected, model=proposal["model"], answers_sha256=digest(answers),
                    activity=activity, report=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("trial", type=Path)
    shared.add_argument("dataset", type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("prepare", parents=[shared])
    plan.add_argument("--pin", required=True)
    plan.add_argument("--model", required=True)
    capture = actions.add_parser("run", parents=[shared])
    capture.add_argument("--confirm", required=True, metavar="PROPOSAL_SHA256")
    capture.add_argument("--reviewer", required=True)
    capture.add_argument("--limit", type=int)
    score = actions.add_parser("report", parents=[shared])
    score.add_argument("--proposal", required=True)
    args = parser.parse_args()
    if args.action == "prepare":
        terms = prepare(args.trial, args.dataset, args.pin, args.model)
        result = dict(proposal=terms, sha256=digest(terms))
    elif args.action == "run":
        result = run(args.trial, args.dataset, args.confirm, args.reviewer, confirm=True, limit=args.limit)
    else:
        result = report(args.trial, args.dataset, args.proposal)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
