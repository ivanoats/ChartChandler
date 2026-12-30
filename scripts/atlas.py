"""Isolated, local-only synthetic atlas benchmark. Never uses operator approvals."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from chart_chandler.contracts import ROOT, save
from chart_chandler.data.atlas import CATALOG, PROFILES, draft
from chart_chandler.workflow import Factory


def interrupt(folder, job):
    # Exercise the narrow crash window after the first repaired render is durable.
    rename = Path.rename

    def fault(path, target):
        result = rename(path, target)
        artifact = target / "artifacts" / "run.json"
        if artifact.exists() and json.loads(artifact.read_bytes())["versions"]["placement"] == "alternates":
            os._exit(42)
        return result

    Path.rename = fault
    Factory(folder, lease_seconds=2).work(job)
    raise RuntimeError("No revised render was interrupted")


def exercise(folder, spec):
    factory = Factory(folder)
    record = factory.store.create(spec)
    approval = factory.authority.approve(record["id"], record["spec_sha256"], "TEST DOUBLE · synthetic atlas")
    jobs = []
    for interrupted in (True, False):
        job = factory.enqueue(approval["id"])
        if interrupted:
            proc = subprocess.run([sys.executable, __file__, "--interrupt", str(folder), job], timeout=150)
            if proc.returncode != 42:
                raise RuntimeError(f"Repair crash window missed for {job}")
            time.sleep(2.1)
        state = factory.work(job)
        events = factory.jobs.events(job)
        recovered = any(e["state"] == "RENDERING" and e["detail"] == "recover" for e in events)
        if recovered != interrupted or state["state"] != "BLOCKED" or not state.get("decisions"):
            raise RuntimeError(f"Unexpected job status for {job}: {events}")
        report = json.loads(factory.jobs.artifact(job,"evaluate","evaluation.json"))
        required = {k:"unverified" if k in ("VIS-01","RUN-01") else "pass" for k in spec["acceptance_checks"]}
        if report["accepted"] or {c["id"]:c["verdict"] for c in report["checks"]} != required:
            raise RuntimeError(f"Unexpected evaluation for {job}: {report}")
        print(spec["id"], job, "recovered" if recovered else "clean", state["repairs"], flush=True)
        jobs.append(job)
    return jobs


def run(folder, sources, profiles):
    records = []
    Factory(folder)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for slug in sources:
            for profile in profiles:
                work = {m:pool.submit(exercise, folder, draft(slug,m,profile)) for m in ("print","web")}
                jobs = {m:task.result() for m,task in work.items()}
                records.append(dict(source=slug, profile=profile, jobs=jobs))
                save(folder/"pairs.json", records)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=sorted(CATALOG))
    parser.add_argument("--style", choices=sorted(PROFILES))
    parser.add_argument("--interrupt", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.interrupt:
        interrupt(Path(args.interrupt[0]), args.interrupt[1])
    (ROOT/"runs").mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=ROOT/"runs",prefix="atlas-"))
    print(root, flush=True)
    run(root, [args.source] if args.source else CATALOG, [args.style] if args.style else PROFILES)
