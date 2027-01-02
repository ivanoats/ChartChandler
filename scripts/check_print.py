"""Run the native QGIS checks for print. Needs the adapter's pinned QGIS, as in docker/print.Dockerfile.

Web guides and maps need Chromium and stay with check_portability.py and guidebook.py.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ("larchwater-print", "larchwater-2-print")
ADAPTER = [sys.executable, "-m", "unittest", "discover", "-s", "adapters/qgis/tests", "-v"]
NATIVE = [sys.executable, "-m", "unittest", "-v", "tests.renderers.print.test_print",
          "tests.renderers.print.test_geographic", "tests.renderers.print.test_batch"]
BENCHMARK = [sys.executable, "scripts/benchmark.py", "--example"]


def run(args):
    start = time.monotonic()
    result = subprocess.run(args, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            check=False, env=dict(os.environ, CHART_CHANDLER_NATIVE="1"))
    return args, result.returncode, result.stdout, time.monotonic() - start


def study():
    """Draw the terrain study, then measure its files with GeoPandas and Pillow."""
    args, code, output, seconds = run([sys.executable, "scripts/larchwater.py"])
    if code:
        return args, code, output, seconds
    folder = output.strip().splitlines()[-1]
    checked = run([sys.executable, "tests/design/check_larchwater.py", folder])
    return checked[0], checked[1], output + checked[2], seconds + checked[3]


def guide(name):
    """One interrupted and one clean job. The independent checks read only the delivered files."""
    from benchmark import benchmark
    folder = Path(tempfile.mkdtemp(prefix="guide-", dir=ROOT / "runs"))
    print(folder, flush=True)
    for fault in (True, False):
        row = benchmark(folder, name, fault)
        if {key for key, verdict in row["checks"].items() if verdict != "pass"} != {"RUN-01", "VIS-01"}:
            sys.exit(f"Unexpected verdicts {row['checks']}")


def main():
    if sys.argv[1:2] == ["--guide"] and sys.argv[2:] in ([name] for name in GUIDES):
        guide(sys.argv[2])
        return
    if sys.argv[1:]:
        raise SystemExit("Usage: python scripts/check_print.py")
    (ROOT / "runs").mkdir(exist_ok=True)
    commands = [ADAPTER, NATIVE, [*BENCHMARK, "synthetic-print"], [*BENCHMARK, "fictional-print", "--pending"],
                *([sys.executable, __file__, "--guide", name] for name in GUIDES)]
    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 2) // 2)) as pool:
        pending = [pool.submit(study), *(pool.submit(run, command) for command in commands)]
        failed = False
        for job in pending:
            args, code, output, seconds = job.result()
            failed |= bool(code)
            print(f"{'FAILED' if code else 'ok':6} {seconds:6.1f}s  {' '.join(map(str, args[1:]))}", flush=True)
            if code or args in (ADAPTER, NATIVE):
                print(output, flush=True)
            # A skipped native test proves nothing about the renderer.
            if args in (ADAPTER, NATIVE) and "skipped" in output:
                print("Native tests were skipped", flush=True)
                failed = True
    print(json.dumps(dict(passed=not failed, human_review="pending")))
    sys.exit(failed)


if __name__ == "__main__":
    main()
