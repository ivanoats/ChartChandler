"""Smoke-test the installed proposal CLI without registering a job or keeping its output."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
FACTORY = ROOT / "services/factory"
BRIEF = ROOT / "examples/intake/workshop.json"
CLI = Path(sysconfig.get_path("scripts")) / "chart-chandler"


def verify_environment():
    expected = (ROOT / ".python-version").read_text().strip()
    if (FACTORY / ".python-version").read_text().strip() != expected:
        raise ValueError("the repository and factory Python pins disagree")
    if platform.python_version() != expected:
        raise ValueError(f"expected Python {expected}, found {platform.python_version()}. "
                         "Run uv sync --project services/factory --frozen")
    module = find_spec("chart_chandler")
    if (Path(sys.prefix).resolve() != (FACTORY / ".venv").resolve()
            or not module or not module.origin
            or Path(module.origin).resolve() != FACTORY / "chart_chandler/__init__.py"):
        raise ValueError("use the checkout's environment. Run "
                         "uv run --project services/factory --frozen python scripts/verify_setup.py")
    if not CLI.is_file():
        raise ValueError("chart-chandler is missing. Run uv sync --project services/factory --frozen")
    print(f"Python {expected} | CLI {CLI}")


def check(folder, source, sheets, scale, *, payload=None):
    review = folder / f"review-{sheets}.html"
    env = dict(os.environ, CHART_CHANDLER_ROOT=str(folder))
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE", "PYTHONSTARTUP"):
        env.pop(key, None)
    result = subprocess.run([CLI, "propose", source, "--html", review], cwd=folder, env=env,
                            input=payload, capture_output=True, timeout=60)
    if result.returncode:
        detail = result.stderr.decode(errors="replace").strip()[-400:] or f"exit code {result.returncode}"
        raise ValueError(f"the installed CLI failed for the {sheets}-sheet workshop plan. {detail}")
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
    verify_environment()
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
