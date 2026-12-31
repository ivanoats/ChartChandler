"""Run every test file in parallel, list each skipped test and refuse unexpected skips with --strict.

--trials first creates the synthetic worker runs that some tests inspect. It needs Chromium.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SUITES = (ROOT / "tests", ROOT / "adapters/qgis/tests")
TRIALS = {"CHART_REVIEW_TRIAL_RUNS": "review_trials.py", "CHART_ATLAS_TRIAL_RUNS": "brief_trials.py"}
# These need the macOS QGIS application, runs made with it, or the private S13 study material.
# Removing a line is welcome. Adding one needs a reason in the pull request.
EXPECTED = {
    "acceptance.test_active.",
    "acceptance.test_benchmark.",
    "acceptance.test_pilot_sheets.",
    # Separate private S13 answer keys and locally generated matching sheets.
    "acceptance.test_pilot_masking.MaskedHoldouts.",
    "acceptance.test_pilot_editions.PracticeExamples.",
    "acceptance.test_label_attachments.LabelAttachments.",
    "acceptance.test_matched_stage_proofs.MatchedStageProofs.",
    "test_guided_pilot.GuidedPilotTests.",
    "test_pilot_factors.PipelineTests.test_version_five_freezes_main_and_teaching_artwork",
    "test_pilot_compositions.LayoutTests.test_every_approved_map_matches_its_assignment",
    # S13 edition fonts and the pinned external rasterizer require the equipped Mac.
    "acceptance.test_pilot_stages.StageChecks.test_poppler_decoded_proof_rejects_changed_pixel_and_pdfium_substitution",
    "renderers.print.test_stage_dispatch.DispatchTests.test_independent_stages_repeat_without_original_implementations",
    "renderers.print.test_editions.EditionTests.test_map_interiors_vary_with_palette_geography_and_placement_policy_fixed",
    "renderers.print.test_folio.FolioTests.test_print_caption_follows_map_on_overview_and_facing_pages",
    "renderers.print.test_frieze.FriezeTests.",
    "renderers.print.test_print_symbols.PrintSymbolTests.",
    "acceptance.test_review.",
    "renderers.print.test_geographic.GeographicPrintTests.test_projected_bundle",
    "renderers.print.test_print.",
    "test_benchmark_records.PendingExportTests.",
    "test_pending_worker.PendingCopyTests.",
    "test_pilot.",
    "test_standalone.Standalone.test_native_sheet",
}


def child(suite, module, report):
    sys.path.insert(0, suite)
    sys.path.insert(1, str(ROOT))
    tests = unittest.defaultTestLoader.loadTestsFromName(module)
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    Path(report).write_text(json.dumps(dict(
        ran=result.testsRun, skipped=[(test.id(), reason) for test, reason in result.skipped])))
    sys.exit(not result.wasSuccessful())


def trial(item):
    key, script = item
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, text=True,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if run.returncode:
        raise SystemExit(f"{script} failed\n{run.stdout}")
    folder = run.stdout.splitlines()[0]
    print(f"{script} wrote {folder}", flush=True)
    return key, folder


def check(suite, path, env, folder):
    module = ".".join(path.relative_to(suite).with_suffix("").parts)
    report = Path(folder) / (suite.parent.name + "-" + module + ".json")
    start = time.monotonic()
    run = subprocess.run([sys.executable, __file__, "--child", str(suite), module, str(report)], cwd=ROOT,
                         env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    result = json.loads(report.read_bytes()) if report.exists() else dict(ran=0, skipped=[])
    print(f"{'FAILED' if run.returncode else 'ok':6} {time.monotonic()-start:6.1f}s  {result['ran']:3} tests  {module}",
          flush=True)
    return dict(result, module=module, output=run.stdout if run.returncode else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", action="store_true", help="Create synthetic runs and use Chromium")
    parser.add_argument("--strict", action="store_true", help="Fail when a test outside the expected list is skipped")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--child", nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        child(*args.child)
    env = dict(os.environ)
    with TemporaryDirectory() as folder, ThreadPoolExecutor(max_workers=args.jobs) as pool:
        if args.trials:
            env["CHART_BROWSER_TESTS"] = "1"
            env.update(pool.map(trial, TRIALS.items()))
        files = [(suite, path) for suite in SUITES for path in suite.rglob("test_*.py")]
        files.sort(key=lambda item: item[1].stat().st_size, reverse=True)  # Long files first
        results = list(pool.map(lambda item: check(*item, env, folder), files))
    failed = [r for r in results if r["output"]]
    for item in failed:
        print(f"\n===== {item['module']}\n{item['output']}")
    skipped = [entry for r in results for entry in r["skipped"]]
    print(f"\n{sum(r['ran'] for r in results)} tests, {len(failed)} failed files, {len(skipped)} skipped")
    for name, reason in skipped:
        print(f"  skipped {name}: {reason}")
    surprises = [name for name, _ in skipped if not any(name.startswith(prefix) for prefix in EXPECTED)]
    if args.strict and surprises:
        print("\nUnexpected skips. Run these tests or explain the new skip in scripts/run_tests.py:")
        print("\n".join("  " + name for name in surprises))
    sys.exit(bool(failed or args.strict and surprises))


if __name__ == "__main__":
    main()
