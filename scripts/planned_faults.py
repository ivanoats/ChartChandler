"""Run real offline Copper Vale jobs through multiple process deaths and both repairs."""
from collections import Counter
import hashlib
import json
from multiprocessing import get_context
import os
from pathlib import Path
import sys
import tempfile
import time

from chart_chandler import runner
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.human_review import prepare, status
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory

# Each fault targets the next occurrence of its stage in the same job.
FAULTS = ("selection", "render", "candidate", "evaluate", "evidence", "repair")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def child(root, job, fault):
    """Install process-local probes. Never pass a fault parameter to the worker."""
    def audit(event, args):
        if event in {"socket.connect", "socket.sendto", "socket.getaddrinfo", "socket.gethostbyname"}:
            (root / "network-attempt").touch()
            raise PermissionError("Offline worker attempted network access")

    sys.addaudithook(audit)
    staging = root / job / "staging"
    produce = runner.Runner._produce
    rename = Path.rename
    write = Path.write_bytes
    write_exclusive = runner._write
    schedule = runner.Runner._schedule_repair

    def counted(callback, raw, stage, *args):
        with (root / (job + ".calls")).open("a") as log:
            print(stage, file=log)
        return produce(callback, raw, stage, *args)

    def partial(path, data):
        if fault == "selection" and staging in path.parents and path.name == "design-plan.json":
            write(path, data[:13])
            os._exit(42)
        return write(path, data)

    def evaluation(path, data):
        if fault == "evaluate" and path.name == "evaluation.json":
            write_exclusive(path, data[:13])
            os._exit(42)
        return write_exclusive(path, data)

    def moved(path, target):
        result = rename(path, target)
        if target.parent == root / job / "attempts":
            stage = json.loads((target / "manifest.json").read_bytes())["stage"]
            if stage == fault:
                os._exit(42)
        return result

    def repaired(*args):
        result = schedule(*args)
        if fault == "repair":
            os._exit(42)
        return result

    runner.Runner._produce = staticmethod(counted)
    runner.Runner._schedule_repair = repaired
    runner._write = evaluation
    Path.write_bytes = partial
    Path.rename = moved
    Factory(root, lease_seconds=1).work(job)


def checkpoints(root, job):
    # Directory identity detects replacement even if the bytes are identical.
    return {p.name: (p.stat().st_ino, hashlib.sha256((p / "manifest.json").read_bytes()).hexdigest())
            for p in (root / job / "attempts").iterdir()}


def execute(factory, approval, faults):
    root = factory.jobs.runs
    job = factory.enqueue(approval["id"])
    timestamps = []
    prior = {}
    for fault in (*faults, None):
        process = get_context("spawn").Process(target=child, args=(root, job, fault))
        process.start()
        process.join(180)
        if process.is_alive():
            process.kill()
            process.join()
            raise RuntimeError("Native worker timeout")
        require(not (root / "network-attempt").exists(), "Unexpected network activity")
        events = factory.jobs.events(job)
        require(process.exitcode == (42 if fault else 0), f"Missed {fault} in {job}: {events[-2:]}")
        current = checkpoints(root, job)
        require(prior.items() <= current.items(), "Replaced checkpoint")
        prior = current
        if fault:
            last = events[-1]
            window = {"selection": "partial", "evaluate": "partial", "repair": "after-commit"}.get(
                fault, "after-rename")
            expected = "REPAIRING" if fault == "repair" else runner.PENDING_STAGES[fault]
            require(last["state"] == expected, "Wrong fault boundary")
            with factory.jobs._transaction() as db:
                row = factory.jobs._row(db, job)
                require(bool(row["pending"]) == (window == "after-rename"), "Unexpected intent")
                if row["pending"]:
                    intent = json.loads(row["pending"])
                    require(current[intent["key"]][1] == intent["manifest"], "Missing durable intent")
            timestamps.append(dict(stage=fault, window=window, event=last["id"], attempts=len(current)))
            print(job, fault, window, flush=True)
            time.sleep(max(0, row["expires"] - time.time()) + .1)

    result = factory.jobs.status(job)
    require(result["state"] == "BLOCKED" and status(factory, job)["state"] == "AWAITING_REVIEW",
            "Missing independent review stop")
    require(factory.work(job) == result and factory.jobs.events(job) == events, "Terminal replay advanced")
    expected = ["source", "design", "selection", *runner.ATTEMPT * 3]
    calls = (root / (job + ".calls")).read_text().splitlines()
    if faults:
        for stage in ("selection", "evaluate"):
            expected.insert(expected.index(stage), stage)
    require(calls == expected, f"Unexpected callback order {calls}")
    require(result["repairs"] == ({"selection": 1, "evaluate": 1, "render": 2} if faults else {"render": 2}),
            "Unexpected restart charges")
    counts = Counter(e["detail"] for e in events)
    require([counts[k] for k in ("recover", "retry", "resume")] == ([3, 2, 1] if faults else [0, 0, 0]),
            "Unexpected recovery trace")
    require(set(prior) == {Path(path).parent.name for path in result["outputs"].values()}
            and len(prior) == len(result["outputs"]) == 15, "Extra or missing checkpoint")
    orphans = [p for p in (root / job / "staging").glob("*/artifacts/*.json") if p.stat().st_size == 13]
    require(len(orphans) == (2 if faults else 0), "Partial write was lost or consumed")
    rounds = []
    for suffix in ("-0", "-1", ""):
        def item(stage, file):
            return json.loads(factory.jobs.artifact(job, stage + suffix, file + ".json"))
        run = item("render", "run")
        candidate = item("candidate", "candidate-manifest")
        qa = item("evidence", "qa-report")
        require(qa["candidate_hash"] == digest(candidate) and run["approval_sha256"] == digest(approval),
                "Unbound evidence")
        rounds.append(dict(products=run["sha256"], candidate=digest(candidate), qa=digest(qa),
                           placement=run["versions"]["placement"]))
    return dict(job=job, faults=timestamps, calls=calls, charges=result["repairs"], attempts=rounds,
                events_sha256=digest(events), state=result["state"])


def main():
    (ROOT / "runs").mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=ROOT / "runs", prefix="planned-faults-"))
    print(folder, flush=True)
    factory = Factory(folder / "runs")
    proposal = propose(json.loads((ROOT / "examples/intake/trail-class.json").read_bytes()))
    results = {}
    for spec in drafts(proposal):
        medium = spec["medium"]
        draft = factory.store.create(spec)
        approval = factory.authority.approve(draft["id"], digest(spec), "TEST DOUBLE · synthetic benchmark only")
        require(approval["max_cost_usd"] == spec["limits"]["max_cost_usd"] == 0, "Expected zero budget")
        clean = execute(factory, approval, ())
        recovered = execute(factory, approval, FAULTS)
        for first, second in zip(clean["attempts"], recovered["attempts"], strict=True):
            require(first["products"] == second["products"] and first["placement"] == second["placement"]
                    and first["candidate"] != second["candidate"] and first["qa"] != second["qa"],
                    "Changed products or reused evidence")
        packet = prepare(factory, recovered["job"], folder / medium, repeat=clean["job"])
        require(packet["can_approve"], "Recovered job lacks review evidence")
        results[medium] = dict(clean=clean, recovered=recovered)
        save(folder / "results.json", results)
        print(medium, "reconciled", flush=True)


if __name__ == "__main__":
    main()
