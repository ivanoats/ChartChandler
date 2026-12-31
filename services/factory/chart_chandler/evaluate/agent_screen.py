"""Offline paired screen of a single local review/repair model against rules on the public print tasks."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

from ..contracts import canonical, digest, validate
from . import agent_trials, atlas, local, planned
from .atlas import require

LOCAL = "local-review-repair"
WORKERS = {"rules": "factory-0.3.1-planned", LOCAL: "factory-0.3.1-visual"}
ACTIVITY = {"started", "capture-failed", "captured", "finished", "worker-failed"}


def plan(model, repeats=1):
    oracle, pin = agent_trials.protocol()
    require(type(repeats) is int and 1 <= repeats <= oracle["repeats"], "Invalid repeat count")
    require(isinstance(model, dict) and set(model) == {"provider", "name", "revision"}
            and model["provider"] == "ollama" and isinstance(model["name"], str) and model["name"].strip()
            and isinstance(model["revision"], str) and re.fullmatch("[0-9a-f]{64}", model["revision"]),
            "Expected a local model name and revision")
    slots = [dict(condition=condition, case=case, repeat=i, job=None)
             for i in range(1, repeats + 1) for case in oracle["maps"] for condition in WORKERS]
    return dict(version="agent-screen-1", protocol_sha256=pin, model=model, repeats=repeats, slots=slots)


def _ledger(runs, ids):
    if not ids and not (runs / "jobs.sqlite3").exists():
        return {}
    uri = local(runs, "jobs.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT id, state, version, spec_hash, approval_hash,
                   EXISTS(SELECT 1 FROM events WHERE job = jobs.id AND detail = 'start') AS started,
                   (SELECT detail FROM events WHERE job = jobs.id ORDER BY id DESC LIMIT 1) AS last_event
            FROM jobs
        """)
        ledger = {row["id"]: row for row in rows}
    require(set(ledger) == ids, "The dedicated ledger must contain exactly the assigned jobs")
    return ledger


def _check_input(slot, row, runs, model, task):
    folder = runs / slot["job"]
    grant = atlas.read(folder, "approval.json")
    spec = atlas.read(folder, "spec.json")
    require(row["version"] == WORKERS[slot["condition"]] and row["approval_hash"] == digest(grant)
            and row["spec_hash"] == digest(spec) and spec["synthetic"] and spec["medium"] == "print"
            and planned.binding(spec)["answers"] == task, "Different print task or policy")
    if slot["condition"] == LOCAL:
        validate("agents/approval-v2", grant)
        require(all(role["model"] == model["name"] for role in grant["agents"].values()), "Different model")
        grant = grant["approval"]
    validate("approval", grant)
    require(grant["spec_sha256"] == row["spec_hash"], "Different approved spec")


def _observe(slot, runs, row, model, task, activity, expected_pin=None):
    if row is None:
        return dict(**slot, outcome="not-enqueued", attempted=False, seconds=None)
    status, seconds = activity.get("status"), activity.get("seconds")
    attempted = bool(row["started"] or activity)
    result = dict(**slot, attempted=attempted, state=row["state"], activity=status, seconds=seconds,
                  spec_sha256=row["spec_hash"])
    try:
        _check_input(slot, row, runs, model, task)
        require(expected_pin is None or row["spec_hash"] == expected_pin, "Wrong proposal spec")
        if row["state"] == "APPROVED":
            progress = {None: "queued", "capture-failed": "capture-failed",
                        "captured": "captured", "worker-failed": "worker-failed"}
            return dict(**result, outcome=progress.get(status, "incomplete"))
        if row["state"] != "BLOCKED" or row["last_event"] != "independent checks incomplete or failed":
            return dict(**result, outcome="worker-failed" if row["state"] in {"FAILED", "CANCELLED", "BLOCKED"}
                        else "incomplete")
        critic = slot["condition"] == LOCAL
        evidence = agent_trials.inspect_job(runs, slot["job"], task, critic=critic)
        if critic:
            identities = evidence["observed_models"]
            require(identities and all(m == model for m in identities.values()), "Different observed model")
        counts = evidence["counts"]
        if evidence["selected_attempt"] is None:
            outcome = "no-candidate"
        elif counts["sheets_abstained"]:
            outcome = "abstained" if counts["sheets_abstained"] == counts["sheets_reviewed"] else "partial-abstention"
        else:
            outcome = "evaluated"
        return dict(**result, outcome=outcome, evidence=evidence)
    except (KeyError, TypeError, ValueError, IndexError, OSError, OverflowError, RecursionError, AttributeError) as exc:
        # An invalid record consumes its scheduled place. Never print provider text or count it as clean.
        return dict(**result, outcome="invalid", error=type(exc).__name__)


def _coverage(rows):
    measured = [r["evidence"] for r in rows if "evidence" in r]
    totals = Counter()
    for result in measured:
        totals.update(result["counts"])
    times = [r["seconds"] for r in rows if r["attempted"] and r["seconds"] is not None]
    return dict(planned=len(rows), enqueued=sum(r["job"] is not None for r in rows),
                attempted=sum(r["attempted"] for r in rows), measured=len(measured),
                selected=sum(r["selected_attempt"] is not None for r in measured),
                outcomes=Counter(r["outcome"] for r in rows), measured_counts=totals,
                timed=len(times), mean_timed_seconds=sum(times) / len(times) if times else None)


def _pair(control, local_job):
    require(control["condition"] == "rules" and local_job["condition"] == LOCAL,
            "Expected a rules control followed by a local review and repair job")
    require(control["case"] == local_job["case"] and control["repeat"] == local_job["repeat"],
            "Paired jobs must have the same case and repeat")
    result = dict(case=control["case"], repeat=control["repeat"], rules=control["outcome"],
                  local=local_job["outcome"], delta_unresolved_faults=None)
    if all(r.get("evidence", {}).get("selected_attempt") is not None for r in (control, local_job)):
        if control["spec_sha256"] != local_job["spec_sha256"]:
            return dict(**result, status="different-inputs")
        result["delta_unresolved_faults"] = (local_job["evidence"]["counts"]["unresolved_faults"]
                                             - control["evidence"]["counts"]["unresolved_faults"])
        return dict(**result, status="paired")
    return dict(**result, status="missing-candidate")


def score(schedule, runs, activity=None, *, proposal=None):
    """Score all scheduled slots in a dedicated, quiescent ledger, never a hand-picked subset."""
    frozen = plan(schedule["model"], schedule["repeats"])
    slots = schedule["slots"]
    blank = [dict(slot, job=None) for slot in slots]
    require(canonical(dict(schedule, slots=blank)) == canonical(frozen), "Schedule differs from the frozen cases")
    jobs = [slot["job"] for slot in slots if slot["job"] is not None]
    require(all(isinstance(job, str) and re.fullmatch("[0-9a-f]{32}", job) for job in jobs) and len(set(jobs)) == len(jobs),
            "Expected unique local job IDs")
    activity = {} if activity is None else activity
    require(isinstance(activity, dict) and set(activity) <= set(jobs), "Unknown activity job")
    for item in activity.values():
        require(item["status"] in ACTIVITY, "Unknown activity status")
        if item.get("seconds") is not None:
            agent_trials._time(item["seconds"])
    ledger = _ledger(runs, set(jobs))
    oracle, _ = agent_trials.protocol()
    pins = {}
    if proposal is not None:
        pins = proposal["specs"]
        require(proposal["version"] == "local-screen-1" and proposal["max_cost_usd_per_job"] == 0
                and all(canonical(schedule[k]) == canonical(proposal[k]) for k in ("model", "repeats", "protocol_sha256"))
                and set(pins) == set(oracle["maps"]) and all(re.fullmatch("[0-9a-f]{64}", p) for p in pins.values()),
                "Schedule differs from local proposal")
    rows = [_observe(slot, runs, ledger.get(slot["job"]), frozen["model"], oracle["maps"][slot["case"]],
                     activity.get(slot["job"], {}), pins.get(slot["case"])) for slot in slots]
    pairs = [_pair(a, b) for a, b in zip(rows[::2], rows[1::2], strict=True)]
    return dict(protocol_sha256=frozen["protocol_sha256"], plan_sha256=digest(frozen), schedule_sha256=digest(schedule),
                proposal_sha256=digest(proposal) if proposal is not None else None,
                model=frozen["model"], observations=rows, coverage=_coverage(rows),
                by_condition={k: _coverage([r for r in rows if r["condition"] == k]) for k in WORKERS},
                pairs=pairs, paired=sum(p["status"] == "paired" for p in pairs),
                complete_matrix=False, decision="insufficient evidence", blind_preference=None,
                limitations=["Rules handle intake and design in both conditions. This is a public print subset.",
                             "Pre-worker activity and elapsed seconds are operator records. Identity is recorded, "
                             "not independently authenticated. Abstentions leave missed targets in the counts."])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", required=True, type=Path)
    parser.add_argument("--activity", type=Path)
    parser.add_argument("--proposal", type=Path)
    parser.add_argument("schedule", type=Path)
    args = parser.parse_args(argv)

    def read(path):
        return json.loads(path.read_bytes(), object_pairs_hook=agent_trials._unique)

    try:
        result = score(read(args.schedule), args.runs, read(args.activity) if args.activity else None,
                       proposal=read(args.proposal) if args.proposal else None)
        print(json.dumps(result, allow_nan=False, indent=2))
        return 0
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError) as exc:
        print(f"Invalid screen inputs ({exc})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
