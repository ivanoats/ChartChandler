"""Generate clean and interrupted synthetic review controls without a review decision."""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory

if __package__:
    from scripts.benchmark import CRASH_LEASE
else:
    from benchmark import CRASH_LEASE


def crash(root, job):
    # A durable intent exists. Move the render, then lose the process before
    # the checkpoint transaction commits. Recovery must adopt those exact bytes.
    import os
    original = Path.rename

    def interrupt(path, target):
        result = original(path, target)
        if json.loads((target/"manifest.json").read_bytes())["stage"] == "render":
            os._exit(42)
        return result

    Path.rename = interrupt
    Factory(root, lease_seconds=CRASH_LEASE).work(job)


def main():
    (ROOT/"runs").mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="human-proof-"))
    print(root, flush=True)
    factory = Factory(root/"runs")
    pairs = {}
    example = json.loads((ROOT/"examples/intake/workshop.json").read_bytes())
    for spec in drafts(propose(example)):
        draft = factory.store.create(spec)
        decision = factory.authority.approve(draft["id"], digest(spec), "TEST DOUBLE · synthetic benchmark only")
        pair = pairs[spec["medium"]] = {}
        for label in ("clean", "recovered"):
            job = pair[label] = factory.enqueue(decision["id"])
            if label == "recovered":
                child = subprocess.run([
                    sys.executable, "-c",
                    "from review_trials import Path, crash, sys; crash(Path(sys.argv[1]), sys.argv[2])",
                    str(root/"runs"), job,
                ], cwd=Path(__file__).resolve().parent, timeout=120)
                if child.returncode != 42:
                    raise RuntimeError("Expected a forced exit during render commit")
                time.sleep(CRASH_LEASE + .1)
            result = factory.work(job)
            if result["state"] != "BLOCKED" or "evidence" not in result["outputs"]:
                raise RuntimeError(f"Review gate missing for {job}")
            print(spec["medium"], label, job, flush=True)
        save(root/"jobs.json", pairs)
    from chart_chandler.human_review import prepare
    for medium, pair in pairs.items():
        result = prepare(factory, pair["clean"], root/medium, repeat=pair["recovered"])
        if not result["can_approve"]:
            raise RuntimeError("Independent evidence is incomplete")
        print(root/medium/"review.html")


if __name__ == "__main__":
    main()
