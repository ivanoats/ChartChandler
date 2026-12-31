"""Explicitly consented local inference, outside the replay-only print worker."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys
from time import monotonic, time
from uuid import uuid4

from ..contracts import ROOT, canonical, digest
from ..data.atlas import read
from ..evaluate import agent_screen
from ..intake import propose
from ..intake.bridge import drafts
from ..runner import Busy, _sync_dir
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
    _sync_dir(path.parent)


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a local trial record {path.name}")
    return json.loads(path.read_bytes())


def _proposal(name, repeats, *, fresh=False):
    model = dict(provider="ollama", name=name, revision=revision(name)[0])
    oracle, pin = agent_screen.protocol(fresh=fresh)
    agent_screen.plan(model, repeats, fresh=fresh)
    specs = {case: drafts(propose(req), version="0.2")[0] for case, req in oracle["maps"].items()}
    terms = dict(version="local-screen-1", protocol_sha256=pin, specs={k: digest(v) for k, v in specs.items()},
                model=model, roles=["critic", "repair"], max_cost_usd_per_job=0, repeats=repeats,
                max_calls_per_job=8, repairs=["alternates", "leaders"], max_repairs=2,
                controls="matched rules", synthetic_only=True, publication=False)
    if fresh:
        terms.update(version="local-screen-2", grounding=oracle["grounding"])
    return terms, specs


def prepare(root, name, repeats, *, fresh=False):
    proposal, specs = _proposal(name, repeats, fresh=fresh)
    root.mkdir(mode=0o700)
    for case, spec in specs.items():
        _write(root / (case + ".mapspec.json"), spec)
    _write(root / "proposal.json", proposal)
    return dict(proposal=proposal, sha256=digest(proposal))


def _confirm(root, expected, reviewer):
    proposal = _read(root / "proposal.json")
    if not reviewer.strip() or digest(proposal) != expected:
        raise ValueError("Review the proposal and confirm its exact digest")
    rebuilt, specs = _proposal(proposal["model"]["name"], proposal["repeats"],
                               fresh=proposal["version"] == "local-screen-2")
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


def _registry(factory):
    with factory.store.connect() as db:
        drafts = {row[0] for row in db.execute("SELECT id FROM drafts")}
        approvals = {row[0] for row in db.execute("SELECT id FROM approvals")}
    return drafts, approvals


def _enqueue(root, factory, schedule, slot, spec, reviewer, extra):
    # The ledger is dedicated and the caller holds the trial lock. Save the
    # pre-slot state before the first independent transaction.
    path = root / f"enqueue-{schedule['slots'].index(slot):02}.json"
    drafts, approvals = _registry(factory)
    binding = dict(schedule_sha256=digest(schedule), slot=slot, spec_sha256=digest(spec), reviewer=reviewer)
    if path.exists() or path.is_symlink():
        intent = _read(path)
        old_drafts, old_approvals = set(intent.pop("drafts")), set(intent.pop("approvals"))
        if intent != binding or not old_drafts <= drafts or not old_approvals <= approvals:
            raise ValueError("Enqueue intent or registry changed")
        drafts -= old_drafts
        approvals -= old_approvals
    else:
        if extra:
            raise ValueError("Trial jobs and schedule disagree")
        _write(path, dict(binding, drafts=sorted(drafts), approvals=sorted(approvals)))
        drafts, approvals = set(), set()

    local = slot["condition"] == agent_screen.LOCAL
    expected = 2 if local else 1
    if (len(drafts) > 1 or len(approvals) > expected
            or (approvals and not drafts) or (extra and len(approvals) != expected)):
        raise ValueError("Ambiguous interrupted enqueue")
    entry = factory.store.get(drafts.pop()) if drafts else factory.store.create(spec)
    if entry["spec_sha256"] != digest(spec) or canonical(entry["spec"]) != canonical(spec):
        raise ValueError("Different draft for interrupted enqueue")
    records = [factory.authority.load(i) for i in approvals]
    base = [r for r in records if "agents" not in r]
    if records and len(base) != 1:
        raise ValueError("Expected one draft approval")
    approval = base[0] if base else factory.authority.approve(entry["id"], digest(spec), reviewer)
    if (approval["draft_id"] != entry["id"] or approval["reviewer"] != reviewer
            or not factory.authority.verify(spec, approval)):
        raise ValueError("Different approval for interrupted enqueue")
    if local:
        # This replay grant records the terms of the single trial confirmation.
        name = schedule["model"]["name"]
        proposal = budget.propose(factory, approval["id"], name, name, 0)
        grants = [r for r in records if "agents" in r]
        grant = grants[0] if grants else budget.confirm(factory, proposal, proposal["sha256"], reviewer)["grant"]
        if (grant["approval"] != approval or grant["reviewer"] != reviewer
                or grant.get("budget_sha256") != proposal["sha256"] or not factory.authority.verify_agents(spec, grant)):
            raise ValueError("Different grant for interrupted enqueue")
        approval = grant
    if not extra:
        return factory.enqueue(approval["id"])
    job, row = next(iter(extra.items()))
    folder = factory.jobs.runs / job
    if (row["state"] != "APPROVED" or row["version"] != agent_screen.WORKERS[slot["condition"]]
            or row["spec_hash"] != digest(spec) or row["approval_hash"] != digest(approval)
            or folder.is_symlink() or digest(_read(folder / "spec.json")) != digest(spec)
            or digest(_read(folder / "approval.json")) != digest(approval)):
        raise ValueError("Unexpected job for interrupted enqueue")
    return job


def _execute(root, factory, slot, proposal, reviewer, activity):
    job = slot["job"]
    start = monotonic()
    prior = activity.get(job, {}).get("seconds") or 0

    def note(status, **details):
        activity[job] = dict(status=status, seconds=prior + monotonic() - start, **details)
        _write(root / "activity.json", activity)

    team = None
    failure = "capture-failed"
    local = slot["condition"] == agent_screen.LOCAL
    captured = local and activity.get(job, {}).get("status") == "captured"
    note("captured" if captured else "started")
    try:
        folder = factory.jobs.runs / job
        grant = _read(folder / "approval.json")
        spec = _read(folder / "spec.json")
        if digest(spec) != proposal["specs"][slot["case"]]:
            raise ValueError("Trial slot refers to a different draft")
        answers = root / ("answers-" + job)
        if local and not captured:
            model = proposal["model"]
            key = digest(proposal)

            def check():
                _refuse_ci()
                consent = _read(root / "consent.json")
                with factory.jobs.snapshot() as db:
                    row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
                if not row or row["state"] != "APPROVED" or row["deadline"] <= time():
                    raise ValueError("Job cancelled, expired or no longer awaiting capture")
                if row["lease"] and row["expires"] > time():
                    raise Busy("already claimed")
                if (row["version"] != agent_screen.WORKERS[agent_screen.LOCAL]
                        or row["spec_hash"] != digest(spec) or row["approval_hash"] != digest(grant)
                        or digest(_read(folder / "approval.json")) != digest(grant)
                        or digest(_read(root / "proposal.json")) != key or consent["proposal_sha256"] != key
                        or consent["reviewer"] != reviewer or consent["model"] != model
                        or consent["cap_usd_per_job"] != 0 or grant["reviewer"] != reviewer
                        or not factory.authority.verify_agents(spec, grant)):
                    raise ValueError("Trial permission changed")

            check()
            slug = spec["reviewed_proposal"]["answers"]["geography"]["source"]
            names = {f["id"]: f["properties"]["name"] for f in json.loads(read(slug, ROOT))["features"]
                     if f["properties"]["kind"] == "stop"}
            calls = root / ("calls-" + job)
            adapter = LocalVision(model, names, calls, proposal["max_calls_per_job"], check,
                                  grounded=proposal["version"] == "local-screen-2")
            if getattr(adapter, "grounding", None) != proposal.get("grounding"):
                raise ValueError("Trial critic differs from the approved proposal")
            capture(factory, grant["id"], answers, adapter)
            note("captured")
        if local:
            if answers.is_symlink():
                raise ValueError("Expected a local answer directory")
            team = Team(Replay(answers), Replay(answers))
        failure = "worker-failed"
        result = factory.work(job, team)
        if result["state"] != "BLOCKED" or "evaluate" not in result["outputs"]:
            raise ValueError(f"Worker stopped in {result['state']}")
        note("finished")
    except Busy as exc:
        # A worker can retain its lease briefly after an interruption.
        note(activity[job]["status"], reason=str(exc)[:240])
        raise
    except (ValueError, RuntimeError, KeyError, TypeError, OSError) as exc:
        note(failure, reason=str(exc)[:240])
    print(slot["case"], slot["repeat"], slot["condition"], job, activity[job], flush=True)


def _refuse_ci():
    if "CI" in os.environ or "GITHUB_ACTIONS" in os.environ:
        raise ValueError("Local trial execution is disabled in CI")


def run(root, expected, reviewer, *, confirm=False, limit=None):
    _refuse_ci()
    if confirm is not True or root.is_symlink():
        raise ValueError("Explicit local trial confirmation required")
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        proposal, specs = _confirm(root, expected, reviewer)
        path = root / "schedule.json"
        schedule = agent_screen.plan(proposal["model"], proposal["repeats"],
                                     fresh=proposal["version"] == "local-screen-2")
        if path.exists():
            stored = _read(path)
            if canonical(dict(stored, slots=[dict(s, job=None) for s in stored["slots"]])) != canonical(schedule):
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
            jobs = {r["id"]: r for r in db.execute("SELECT * FROM jobs ORDER BY rowid")}
        # Slots are assigned serially. Only the last transaction can be ahead of the schedule.
        extra = {key: row for key, row in jobs.items() if key not in ids}
        if (ids != list(jobs)[:len(ids)] or ids != [s["job"] for s in schedule["slots"][:len(ids)]]
                or len(extra) > 1 or not activity.keys() <= set(ids) or len(jobs) > len(schedule["slots"])):
            raise ValueError("Trial jobs and schedule disagree")
        for slot in schedule["slots"]:
            if activity.get(slot["job"], {}).get("status") in ("finished", "capture-failed", "worker-failed"):
                continue
            if limit is not None:
                if limit <= 0:
                    break
                limit -= 1
            if slot["job"] is None:
                slot["job"] = _enqueue(root, factory, schedule, slot, specs[slot["case"]], reviewer, extra)
                extra.clear()
                _write(path, schedule)
            _execute(root, factory, slot, proposal, reviewer, activity)
        return activity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    draft = commands.add_parser("propose", allow_abbrev=False)
    draft.add_argument("directory", type=Path)
    draft.add_argument("--model", required=True)
    draft.add_argument("--streams", action="store_true", help="Use fresh stream tasks and printed-name identification")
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
            print(json.dumps(prepare(args.directory, args.model, args.repeats, fresh=args.streams), indent=2))
            return 0
        activity = run(args.directory, args.sha256, args.reviewer, confirm=args.confirm_local_trials, limit=args.limit)
        return int(any(row["status"] != "finished" for row in activity.values()))
    except (KeyError, ValueError, OSError, RuntimeError, TypeError) as exc:
        print(f"Trial refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
