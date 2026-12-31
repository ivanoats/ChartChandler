"""Smoke-test the installed proposal CLI without registering a job or keeping its output."""
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "examples/intake/workshop.json"
CLI = Path(sysconfig.get_path("scripts")) / "chart-chandler"


def check(folder, source, sheets, scale, *, payload=None):
    review = folder / f"review-{sheets}.html"
    env = dict(os.environ, CHART_CHANDLER_ROOT=str(folder))
    env.pop("PYTHONPATH", None)
    result = subprocess.run([CLI, "propose", source, "--html", review], cwd=folder, env=env,
                            input=payload, capture_output=True, timeout=60)
    if result.returncode:
        raise ValueError(
            f"the installed CLI could not propose the {sheets}-sheet workshop plan. "
            "Run the example under 'Try a map proposal' in the README to see the CLI error."
        )
    proposal = json.loads(result.stdout)
    design = proposal["design"]
    if (proposal["status"] != "proposed" or proposal["answers"]["geography"]["source"] != "juniper-wash"
            or proposal["answers"]["page_budget"] != sheets or design["medium"] != "both"
            or design["page_count"] != sheets or design["scale"] != scale
            or [page["scale"] for page in design["pages"]] != [scale] * sheets):
        raise ValueError(f"unexpected Juniper Wash proposal for a budget of {sheets}")
    html = review.read_text(encoding="utf-8")
    if not all(marker in html for marker in (
            "<h1>Juniper Wash</h1>", "<svg ", "For review only",
            f"<dt>Sheets</dt><dd>{sheets}</dd>", f"<dt>Reference scale</dt><dd>1:{scale:,}</dd>")):
        raise ValueError(f"the {sheets}-sheet HTML review does not match the proposal")
    print(f"Juniper Wash - {sheets} {'sheet' if sheets == 1 else 'sheets'} at 1:{scale:,}")


def main():
    if not CLI.is_file():
        raise ValueError("chart-chandler is missing. Run uv sync --project services/factory --frozen")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        check(folder, BRIEF, 2, 30000)
        brief = json.loads(BRIEF.read_bytes())
        brief["page_budget"] = 1
        check(folder, "-", 1, 40000, payload=json.dumps(brief).encode())
    print("Setup verified. No map was approved or rendered.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Setup verification failed. {exc}")
