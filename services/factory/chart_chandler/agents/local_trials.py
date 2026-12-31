"""Explicitly consented local inference, outside the replay-only print worker."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys
from time import monotonic
from uuid import uuid4

from ..contracts import ROOT, canonical, digest
from ..data.atlas import read
from ..evaluate import agent_screen, agent_trials
from ..intake import propose
from ..intake.bridge import drafts
from ..workflow import Factory
from . import budget
from .answers import Replay
from .capture import capture
from .job import Team
from .local_vision import LocalVision, revision


def _write(path, value):
    temp = path.with_name("." + uuid4().hex)
    with temp.open("xb") as stream:
        stream.write(canonical(value) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a local trial record {path.name}")
    return json.loads(path.read_bytes())


def _proposal(name, repeats):
    model = dict(provider="ollama", name=name, revision=revision(name)[0])
    oracle, pin = agent_trials.protocol()
    agent_screen.plan(model, repeats)
    specs = {case: drafts(propose(req), version="0.2")[0] for case, req in oracle["maps"].items()}
    return dict(version="local-screen-1", protocol_sha256=pin, specs={k: digest(v) for k, v in specs.items()},
                model=model, roles=["critic", "repair"], max_cost_usd_per_job=0, repeats=repeats,
                max_calls_per_job=8, repairs=["alternates", "leaders"], max_repairs=2,
                controls="matched rules", synthetic_only=True, publication=False), specs


def prepare(root, name, repeats):
    proposal, specs = _proposal(name, repeats)
    root.mkdir(mode=0o700)
    for case, spec in specs.items():
        _write(root / (case + ".mapspec.json"), spec)
    _write(root / "proposal.json", proposal)
    return dict(proposal=proposal, sha256=digest(proposal))


def _confirm(root, expected, reviewer):
    proposal = _read(root / "proposal.json")
    if not reviewer.strip() or digest(proposal) != expected:
        raise ValueError("Review the proposal and confirm its exact digest")
    rebuilt, specs = _proposal(proposal["model"]["name"], proposal["repeats"])
    if canonical(rebuilt) != canonical(proposal) or any(
            digest(_read(root / (case + ".mapspec.json"))) != digest(spec) for case, spec in specs.items()):
        raise ValueError("Trial inputs or installed model changed")
    record = dict(version="local-consent-1", proposal_sha256=expected, reviewer=reviewer,
                  model=proposal["model"], cap_usd_per_job=0)
    receipt = root / "consent.json"
    if receipt.exists():
        prior = _read(receipt)
        prior.pop("confirmed_at")
        if prior != record:
            raise ValueError("Different local consent")
    else:
        if (root / "schedule.json").exists() or (root / "ledger").exists():
            raise ValueError("Missing prior consent")
        _write(receipt, dict(record, confirmed_at=datetime.now(timezone.utc).isoformat()))
    return proposal, specs


def _enqueue(factory, spec, reviewer, model):
    entry = factory.store.create(spec)
    approval = factory.authority.approve(entry["id"], digest(spec), reviewer)
    if model is None:
        return factory.enqueue(approval["id"])
    # This grant is only for replay. The local recorder has a separate trial receipt.
    name = model["name"]
    proposal = budget.propose(factory, approval["id"], name, name, 0)
    grant = budget.confirm(factory, proposal, proposal["sha256"], reviewer)["grant"]
    return factory.enqueue(grant["id"])


def _execute(root, factory, slot, proposal, reviewer, activity):
    job = slot["job"]
    start = monotonic()
    prior = activity.get(job, {}).get("seconds") or 0

    def note(status, **details):
        activity[job] = dict(status=status, seconds=prior + monotonic() - start, **details)
        _write(root / "activity.json", activity)

    team = None
    failure = "capture-failed"
    note("started")
    try:
        folder = factory.jobs.runs / job
        grant = _read(folder / "approval.json")
        spec = _read(folder / "spec.json")
        if digest(spec) != proposal["specs"][slot["case"]]:
            raise ValueError("Trial slot refers to a different draft")
        if slot["condition"] == agent_screen.LOCAL:
            model = proposal["model"]
            key = digest(proposal)

            def check():
                consent = _read(root / "consent.json")
                if (digest(_read(root / "proposal.json")) != key or consent["proposal_sha256"] != key
                        or consent["reviewer"] != reviewer or consent["model"] != model
                        or consent["cap_usd_per_job"] != 0 or grant["reviewer"] != reviewer
                        or not factory.authority.verify_agents(spec, grant)):
                    raise ValueError("Trial permission changed")

            check()
            slug = spec["reviewed_proposal"]["answers"]["geography"]["source"]
            names = {f["id"]: f["properties"]["name"] for f in json.loads(read(slug, ROOT))["features"]
                     if f["properties"]["kind"] == "stop"}
            calls = root / ("calls-" + job)
            adapter = LocalVision(model, names, calls, proposal["max_calls_per_job"], check)
            answers = root / ("answers-" + job)
            capture(factory, grant["id"], answers, adapter)
            note("captured")
            team = Team(Replay(answers), Replay(answers))
        failure = "worker-failed"
        result = factory.work(job, team)
        if result["state"] != "BLOCKED" or "evaluate" not in result["outputs"]:
            raise ValueError(f"Worker stopped in {result['state']}")
        note("finished")
    except (ValueError, RuntimeError, KeyError, TypeError, OSError) as exc:
        note(failure, reason=str(exc)[:240])
    print(slot["case"], slot["repeat"], slot["condition"], job, activity[job], flush=True)


def run(root, expected, reviewer, *, confirm=False, limit=None):
    if confirm is not True or root.is_symlink():
        raise ValueError("Explicit local trial confirmation required")
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        proposal, specs = _confirm(root, expected, reviewer)
        path = root / "schedule.json"
        schedule = agent_screen.plan(proposal["model"], proposal["repeats"])
        if path.exists():
            stored = _read(path)
            if dict(stored, slots=[dict(s, job=None) for s in stored["slots"]]) != schedule:
                raise ValueError("Trial schedule changed")
            schedule = stored
        else:
            if (root / "ledger").exists():
                raise ValueError("Missing trial schedule")
            _write(path, schedule)
        factory = Factory(root / "ledger")
        activity = _read(root / "activity.json") if (root / "activity.json").exists() else {}
        ids = [s["job"] for s in schedule["slots"] if s["job"] is not None]
        with factory.jobs.snapshot() as db:
            if len(set(ids)) != len(ids) or set(ids) != {r[0] for r in db.execute("SELECT id FROM jobs")}:
                raise ValueError("Trial jobs and schedule disagree")
        for slot in schedule["slots"]:
            if activity.get(slot["job"], {}).get("status") in ("finished", "capture-failed", "worker-failed"):
                continue
            if limit is not None:
                if limit <= 0:
                    break
                limit -= 1
            if slot["job"] is None:
                model = proposal["model"] if slot["condition"] == agent_screen.LOCAL else None
                slot["job"] = _enqueue(factory, specs[slot["case"]], reviewer, model)
                _write(path, schedule)
            _execute(root, factory, slot, proposal, reviewer, activity)
        return activity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    draft = commands.add_parser("propose", allow_abbrev=False)
    draft.add_argument("directory", type=Path)
    draft.add_argument("--model", required=True)
    draft.add_argument("--repeats", type=int, choices=(1, 2, 3), default=1)
    execute = commands.add_parser("run", allow_abbrev=False)
    execute.add_argument("directory", type=Path)
    execute.add_argument("--sha256", required=True)
    execute.add_argument("--reviewer", required=True)
    execute.add_argument("--confirm-local-trials", required=True, action="store_true")
    execute.add_argument("--limit", type=int, help="Stop after this many additional slots")
    args = parser.parse_args(argv)
    try:
        if args.action == "propose":
            print(json.dumps(prepare(args.directory, args.model, args.repeats), indent=2))
            return 0
        activity = run(args.directory, args.sha256, args.reviewer, confirm=args.confirm_local_trials, limit=args.limit)
        return int(any(row["status"] != "finished" for row in activity.values()))
    except (KeyError, ValueError, OSError, RuntimeError, TypeError) as exc:
        print(f"Trial refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
