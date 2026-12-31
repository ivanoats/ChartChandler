"""Run the same public checks locally and in CI after installing the locked workspace."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
import time

ROOT = Path(__file__).resolve().parents[1]
PYTHON = str(ROOT / "services/factory/.venv/bin/python")


def run(*args, cwd=ROOT, capture=False):
    start = time.monotonic()
    result = subprocess.run(args, cwd=cwd, text=True, stdout=subprocess.PIPE if capture else None)
    print(f"{time.monotonic()-start:6.1f}s  {Path(args[0]).name} {' '.join(args[1:])}", flush=True)
    result.check_returncode()
    return result.stdout


def build():
    run("node", "scripts/s9-types.mjs")
    run("node", "scripts/atlas-types.mjs")
    run("pnpm", "typecheck")
    run("pnpm", "build")


def lint():
    run("ruff", "check", ".")
    run(PYTHON, "scripts/check_links.py")
    run("mypy", cwd=ROOT / "services/factory")


def trials():
    run(PYTHON, "scripts/run_tests.py", "--trials", "--strict")


def packages():
    if "UV_CACHE_DIR" not in os.environ:
        os.environ["UV_CACHE_DIR"] = subprocess.check_output(["uv", "cache", "dir"], text=True).strip()
    run(PYTHON, "scripts/check_distributions.py")


def web():
    run("node", "--test", "tests/renderers/web/coordinates.mjs", "tests/renderers/web/factory-url.mjs",
        "tests/renderers/web/preview.mjs")
    # Exercise both preview formats. Keep raw job records out of CI logs.
    for manifest, command in (
        ("results.json", ("scripts/benchmark.py", "--example", "fictional-web")),
        ("pairs.json", ("scripts/atlas.py", "--source", "copper-vale", "--style", "atlas-survey-v1")),
    ):
        output = run(PYTHON, *command, capture=True)
        directory = Path(output.partition("\n")[0].strip())
        if directory.parent != ROOT / "runs" or not (directory / manifest).is_file():
            sys.exit(f"{command[0]} did not report a completed run directory")
        print("Clean and recovered jobs verified. Human review remains pending.", flush=True)
        run("node", "scripts/studio-smoke.mjs", str(directory))


class SiteHandler(SimpleHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        if isinstance(code, int) and code >= 400:
            super().log_request(code, size)


def site():
    run(PYTHON, "apps/site/scripts/footprints.py", "--check")
    handler = partial(SiteHandler, directory=str(ROOT / "apps/site/out"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run("node", "tests/renderers/web/site.mjs", f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            thread.join()


STEPS = {step.__name__: step for step in (build, lint, trials, packages, web, site)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", nargs="?", choices=STEPS, help="Default is every step in order")
    args = parser.parse_args()
    if not Path(PYTHON).is_file():
        parser.error("Install the factory environment first with uv sync --locked --project services/factory --group lint")
    os.environ["PATH"] = str(Path(PYTHON).parent) + os.pathsep + os.environ["PATH"]
    os.environ["NEXT_TELEMETRY_DISABLED"] = "1"
    try:
        for step in ([args.step] if args.step else STEPS):
            print(f"\nRunning {step}", flush=True)
            STEPS[step]()
    except FileNotFoundError as exc:
        sys.exit(f"{step} requires {exc.filename}. Check the workspace setup and PATH.")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"{step} failed with exit code {exc.returncode}")


if __name__ == "__main__":
    main()
