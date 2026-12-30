"""Interrupt real Meridian Reach web jobs and check v0.3 recovery in a fresh local ledger."""
from hashlib import sha256
import json
from multiprocessing import get_context
import os
from pathlib import Path
import tempfile
import time

from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.workflow import Factory


STATES = dict(source="SOURCING", design="DESIGNING", selection="SELECTING",
              render="RENDERING", candidate="RECORDING", evaluate="EVALUATING",
              evidence="REVIEW_PENDING")


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def interrupt(root, job, stage, action):
    """Exit inside a web render or after the target rename, before commit."""
    if action == "partial":
        write = Path.write_bytes

        def truncate(path, data):
            if path.name == "data.geojson" and root / job / "staging" in path.parents:
                write(path, data[:10])
                os._exit(42)
            return write(path, data)

        Path.write_bytes = truncate
    original = Path.rename

    def rename(path, target):
        result = original(path, target)
        if result.parent == root / job / "attempts":
            manifest = json.loads((result / "manifest.json").read_bytes())
            if action != "partial" and manifest["stage"] == stage:
                os._exit(42)
        return result

    Path.rename = rename
    Factory(root, lease_seconds=1).work(job)


def checkpoints(root, job):
    """Record directory identities as well as hashes to detect replacement."""
    found = {}
    for directory in (root / job / "attempts").iterdir():
        raw = (directory / "manifest.json").read_bytes()
        manifest = json.loads(raw)
        stage = manifest["stage"]
        require(directory.name == manifest["key"] and stage not in found, "Duplicate or partial stage")
        found[stage] = (directory.name, directory.stat().st_ino, sha256(raw).hexdigest())
    return found


def exercise(root, stage, action):
    factory = Factory(root)
    spec = json.loads((ROOT / "examples/fictional-web.json").read_bytes())
    entry = factory.store.create(dict(spec, status="draft"))
    record = factory.authority.approve(entry["id"], entry["spec_sha256"], "TEST DOUBLE · synthetic benchmark only")
    job = factory.enqueue(record["id"], pending=True)
    child = get_context("spawn").Process(target=interrupt, args=(root, job, stage, action))
    child.start()
    child.join(180)
    if child.is_alive():
        child.kill()
        child.join()
        raise RuntimeError("Worker timeout")
    require(child.exitcode == 42, f"Missed {stage} interruption: {factory.jobs.events(job)}")

    before = checkpoints(root, job)
    committed = factory.jobs.status(job)["outputs"]
    prefix = list(STATES)[:list(STATES).index(stage)]
    partial = action == "partial"
    require(list(committed) == prefix and set(before) == (set(prefix) if partial else {*prefix, stage}),
            "Missed interruption window")
    if partial:
        orphan, = (root / job / "staging").glob("*/artifacts/data.geojson")
        require(orphan.stat().st_size == 10, "Missing partial output")
    if action == "cancel":
        factory.jobs.cancel(job)
    else:
        if action == "tamper":
            # Modify only the new test job's already-checkpointed selection.
            (root / committed["selection"] / "design-plan.json").write_bytes(b"{}")
        time.sleep(1.1)  # Allow the interrupted lease to expire naturally.

    resumed = Factory(root)
    state = resumed.work(job)
    events = resumed.jobs.events(job)
    after = checkpoints(root, job)
    require(before.items() <= after.items(), "An existing checkpoint was replaced")
    require(state["state"] == ("CANCELLED" if action == "cancel" else "BLOCKED")
            and not any(e["state"] in {"ACCEPTED", "PACKAGED"} for e in events), "Unexpected promotion")
    require(resumed.work(job) == state and resumed.jobs.events(job) == events, "Terminal replay changed history")
    result = dict(job=job, stage=stage, window="mid-write" if partial else "after-rename",
                  action=action, state=state["state"], repairs=state["repairs"],
                  committed=list(state["outputs"]), terminal_reason=events[-1]["detail"])
    if action in {"cancel", "tamper"}:
        require(state["outputs"] == committed and after == before, "Advanced despite cancellation or tampering")
        return result

    require(events[-1]["detail"] == "independent checks incomplete or failed", "Worker stopped before review")
    require(state["repairs"] == ({stage: 1} if partial else {}), "Wrong restart charge")
    if partial:
        require(orphan.stat().st_size == 10 and len(resumed.jobs.artifact(job, "render", "data.geojson")) > 10,
                "Partial output replaced or promoted")
    for detail, expected in (("start", list(STATES.values())), ("recover", [] if partial else [STATES[stage]]),
                             ("retry", [STATES[stage]] if partial else []),
                             ("checkpoint", list(STATES.values()))):
        require([e["state"] for e in events if e["detail"] == detail] == expected, f"Unexpected {detail} trace")
    require(set(after) == set(STATES) and list(state["outputs"]) == list(STATES), "Incomplete recovery")
    raw = resumed.jobs.artifact(job, "evidence", "qa-report.json")
    report = json.loads(raw)
    candidate = json.loads(resumed.jobs.artifact(job, "candidate", "candidate-manifest.json"))
    original = json.loads(resumed.jobs.artifact(job, "evaluate", "evaluation.json"))
    require(candidate["run_id"] == job and candidate["attempt_id"] == after["render"][0]
            and report["candidate_hash"] == digest(candidate), "QA bound to a different render")
    verdicts = {c["id"]: c["verdict"] for c in report["checks"]}
    require(original["accepted"] is False and not report["human_review_refs"]
            and verdicts == {c["id"]: c["verdict"] for c in original["checks"]}
            and verdicts == {k: "unverified" if k in {"VIS-01", "GEO-03", "RUN-01"} else "pass"
                             for k in spec["acceptance_checks"]}, "Unexpected independent QA result")
    return dict(result, evidence_file_sha256=sha256(raw).hexdigest(), candidate_hash=digest(candidate))


if __name__ == "__main__":
    (ROOT / "runs").mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="worker-faults-", dir=ROOT / "runs"))
    print(root, flush=True)
    cases = [(stage, "resume") for stage in ("selection", "candidate", "evaluate", "evidence")]
    cases.extend([("candidate", "cancel"), ("candidate", "tamper"), ("render", "partial")])
    results = []
    for stage, action in cases:
        result = exercise(root, stage, action)
        print(json.dumps(result), flush=True)
        results.append(result)
    save(root / "results.json", dict(accepted=False, cases=results))
