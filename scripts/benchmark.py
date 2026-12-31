"""Synthetic integration evidence in an isolated test ledger. Never use operator approvals."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from chart_chandler.contracts import ROOT, save
from chart_chandler.evaluate import compare_print_runs
from chart_chandler.workflow import Factory


# Long enough for a heartbeat on a busy machine. The crash trials wait for it to expire.
CRASH_LEASE = 5


def crash_after_render(directory, job):
    rename = Path.rename
    def interrupt(path, target):
        rename(path, target)
        if (target / "artifacts/run.json").exists():
            os._exit(42)
    Path.rename = interrupt
    Factory(directory, lease_seconds=CRASH_LEASE).work(job)


def benchmark(directory, name, interrupt, *, pending=False):
    factory = Factory(directory)
    spec = json.loads((ROOT / "examples" / (name + ".json")).read_bytes())
    entry = factory.store.create(dict(spec, status="draft"))
    record = factory.authority.approve(entry["id"], entry["spec_sha256"], "TEST DOUBLE · synthetic benchmark only")
    job = factory.enqueue(record["id"], pending=pending)
    if interrupt:
        child = subprocess.run([sys.executable, __file__, "--crash", str(directory), job], timeout=180)
        if child.returncode != 42:
            raise RuntimeError(f"Missed crash window: {factory.jobs.events(job)}")
        time.sleep(CRASH_LEASE + .1)
    state = factory.work(job)
    events = factory.jobs.events(job)
    if interrupt and not any(e["detail"] == "recover" and e["state"] == "RENDERING" for e in events):
        raise RuntimeError("Did not recover render")
    if pending and ("evidence" not in state["outputs"] or
                    events[-1]["detail"] != "independent checks incomplete or failed"):
        raise RuntimeError(events)
    if "evaluate" not in state["outputs"]:
        raise RuntimeError(events)
    report = json.loads((directory / state["outputs"]["evaluate"] / "evaluation.json").read_bytes())
    result = {**state, "interrupted":interrupt, "example":name,
              "checks":{c["id"]:c["verdict"] for c in report["checks"]}}
    print(json.dumps(result), flush=True)
    if state["state"] != "BLOCKED" or report["accepted"]:
        raise RuntimeError("Missing visual review did not block acceptance")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--crash", nargs=2, help=argparse.SUPPRESS)
    parser.add_argument("--example", choices=["synthetic-print","fictional-web","fictional-print"], default="synthetic-print")
    parser.add_argument("--pending", action="store_true", help="Record v0.3 evidence on the Meridian Reach pair")
    args = parser.parse_args()
    if args.pending and args.example == "synthetic-print":
        parser.error("--pending requires fictional-print or fictional-web")
    if args.crash:
        crash_after_render(Path(args.crash[0]), args.crash[1])
        sys.exit(1)
    (ROOT / "runs").mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="benchmark-", dir=ROOT / "runs"))
    print(directory, flush=True)
    results = [benchmark(directory, args.example, fault, pending=args.pending) for fault in (True, False)]
    summary = {"jobs":results}
    if args.example.endswith("-print"):
        summary["comparison"] = compare_print_runs(*(directory / r["outputs"]["render"] for r in results))
        print(summary["comparison"])
    save(directory / "results.json", summary)
    pending = {"RUN-01", "VIS-01"}
    if args.example.endswith("-web"):
        pending.add("GEO-03")
    if any({k for k, v in r["checks"].items() if v == "unverified"} != pending
           or "fail" in r["checks"].values() for r in results) or summary.get("comparison",{}).get("verdict") == "fail":
        # CI captures stdout for the benchmark path. Report only verdicts on
        # stderr so an unexpected result stays diagnosable without dumping jobs.
        verdicts = {"checks": [r["checks"] for r in results],
                    "comparison": summary.get("comparison", {}).get("verdict")}
        sys.exit(f"Unexpected benchmark verdicts {json.dumps(verdicts, sort_keys=True)}")
