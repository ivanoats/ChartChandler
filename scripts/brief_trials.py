"""Run all registered synthetic atlas briefs through the pending worker in a new ledger."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from chart_chandler.contracts import ROOT, save
from chart_chandler.design.briefs import CASES, draft
from chart_chandler.workflow import Factory

if __package__:
    from scripts.benchmark import CRASH_LEASE
else:
    from benchmark import CRASH_LEASE


def run_one(root, item):
    job = item["job"]
    if item["interrupted"]:
        child = subprocess.run([sys.executable, str(ROOT/"scripts/benchmark.py"), "--crash", str(root), job],
                               timeout=180)
        if child.returncode != 42:
            raise RuntimeError(f"Missed render interruption for {job}")
        time.sleep(CRASH_LEASE + .1)
    factory = Factory(root)
    state = factory.work(job)
    events = factory.jobs.events(job)
    if (state["state"] != "BLOCKED" or "evidence" not in state["outputs"]
            or events[-1]["detail"] != "independent checks incomplete or failed"
            or [e["state"] for e in events if e["detail"] == "recover"] !=
            (["RENDERING"] if item["interrupted"] else [])):
        raise RuntimeError(f"{job}: {events[-2:]}")
    report = json.loads(factory.jobs.artifact(job, "evidence", "qa-report.json"))
    failed = [c for c in report["checks"] if c["verdict"] != (
        "unverified" if c["id"] in {"VIS-01", "RUN-01"} else "pass")]
    print(item["case"], item["medium"], "resumed" if item["interrupted"] else "clean", job, failed, flush=True)
    if failed:
        raise RuntimeError("Independent inspection failed")


def run():
    (ROOT/"runs").mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="briefs-"))
    print(root, flush=True)
    factory = Factory(root)
    cases = []
    for key in CASES:
        for medium in ("web", "print"):
            for interrupted in (True, False):
                entry = factory.store.create(draft(key, medium))
                approval = factory.authority.approve(entry["id"], entry["spec_sha256"],
                                                     "TEST DOUBLE · synthetic benchmark only")
                job = factory.enqueue(approval["id"], pending=True)
                cases.append(dict(case=key, medium=medium, interrupted=interrupted, job=job))
    save(root/"jobs.json", cases)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda item: run_one(root, item), cases))
    return root


if __name__ == "__main__":
    run()
