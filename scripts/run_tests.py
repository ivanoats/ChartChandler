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
REQUIRED_ATLAS = "acceptance.test_atlas_portability.AtlasPortability.test_clean_and_recovered_atlases"


def skip_policy(env):
    """Each listed ID must be discovered. None means the test must run."""
    from chart_chandler.renderers.print import editions, poppler

    policy = {REQUIRED_ATLAS: None}

    def allow(missing, reason, *names):
        policy.update(dict.fromkeys(names, reason if missing else None))

    native_off = env.get("CHART_CHANDLER_NATIVE") != "1"
    allow(not (env.get("CHART_BROWSER_TESTS") or env.get("CHART_CHANDLER_NATIVE")),
          "Set CHART_BROWSER_TESTS=1 with Chromium installed", "acceptance.test_salish.SalishTests.test_offline_web",
          "test_salish_workflow.ProofBoundary.test_bound_local_annotation",
          "test_preference_browser.PreferenceReader.test_offline_reader",
          "test_skill_workflow.SkillWorkflow.test_offline_reader",
          "acceptance.test_outside_maps.WebReview.test_planted_faults_clean_copy_and_plain_page",
          "acceptance.test_outside_maps.WebReview.test_other_map_libraries")
    allow(native_off, "opt in to native rendering", "test_standalone.Standalone.test_native_sheet")
    allow(native_off, "opt in to native QGIS",
          "renderers.print.test_geographic.GeographicPrintTests.test_projected_bundle",
          "renderers.print.test_print.PrintTests.test_repeat_and_cancel")
    no_benchmarks = not (env.get("CHART_PRINT_RUNS") and env.get("CHART_WEB_RUNS"))
    allow(no_benchmarks, "Set CHART_PRINT_RUNS and CHART_WEB_RUNS to completed benchmark directories",
          "acceptance.test_benchmark.RealBenchmarks.test_recheck_real_jobs_without_touching_reports",
          "acceptance.test_benchmark.RealBenchmarks.test_reject_changed_product_even_when_report_unchanged",
          "acceptance.test_benchmark.RealBenchmarks.test_reject_missing_recovery_even_if_summary_claims_success")
    allow(no_benchmarks, "Set CHART_PRINT_RUNS and CHART_WEB_RUNS to verify the unsigned form",
          "acceptance.test_review.LiveFormTests.test_blank_form_is_bound_and_never_authorizes")
    allow(no_benchmarks, "Needs completed sibling ledgers",
          "test_benchmark_records.PendingExportTests.test_pending_is_complete_and_cannot_supply_a_decision")
    no_pending = not (env.get("CHART_PENDING_PRINT_RUNS") and env.get("CHART_PENDING_WEB_RUNS"))
    allow(no_pending, "Set CHART_PENDING_PRINT_RUNS and CHART_PENDING_WEB_RUNS for v0.3 checkpoints",
          "acceptance.test_active.ActiveLedgerTests.test_missing_authority_and_mixed_pair_fail",
          "acceptance.test_active.ActiveLedgerTests.test_pending_form_binds_all_evidence_and_rejects_rehashed_observations")
    allow(no_pending, "Needs active print and web jobs",
          "test_pending_worker.PendingCopyTests.test_export_preserves_original_records_and_detects_wrong_binding")

    allow(not (editions.FONT_DIR / "Arial Bold.ttf").is_file(), "macOS atlas typefaces",
          "renderers.print.test_editions.EditionTests.test_map_interiors_vary_with_palette_geography_and_placement_policy_fixed",
          "renderers.print.test_folio.FolioTests.test_print_caption_follows_map_on_overview_and_facing_pages",
          "renderers.print.test_frieze.FriezeTests.test_full_bar_intervals_and_safe_text_in_both_frame_sizes",
          "renderers.print.test_print_symbols.PrintSymbolTests.test_symbols_in_map_and_key_and_across_sheets")
    no_poppler = not poppler._BINARY.is_file()
    allow(no_poppler, "Requires local pdftoppm",
          "acceptance.test_pilot_stages.StageChecks.test_poppler_decoded_proof_rejects_changed_pixel_and_pdfium_substitution")
    allow(no_poppler or not (editions.FONT_DIR / "Trebuchet MS Bold.ttf").is_file(),
          "Optional local Poppler build and Field typeface",
          "renderers.print.test_stage_dispatch.DispatchTests.test_independent_stages_repeat_without_original_implementations")

    allow(not env.get("CHART_S13_TRIAL_RUNS"), "Set CHART_S13_TRIAL_RUNS to a completed pilot rehearsal directory",
          "acceptance.test_pilot_sheets.PilotSheets.test_every_task_can_be_resolved_on_delivered_frames")
    allow(not env.get("CHART_S13_TRIAL_RUNS"), "Requires a completed rehearsal",
          "test_pilot.RehearsalTests.test_pinned_replay_preserves_registry_and_all_public_bytes",
          "test_pilot.RehearsalTests.test_stale_pin_sheet_replacement_and_relinked_evidence_fail",
          "test_pilot.RehearsalTests.test_standalone_order_is_limited_to_the_regenerated_deck")
    allow(not env.get("CHART_S13_ATTACHMENT_RUNS"), "Set CHART_S13_ATTACHMENT_RUNS to the revised S13 v6 rehearsal",
          "acceptance.test_label_attachments.LabelAttachments.test_main",
          "acceptance.test_label_attachments.LabelAttachments.test_practice")
    allow(not env.get("CHART_S13_STAGE_PROOFS"), "Set CHART_S13_STAGE_PROOFS to a completed matched Copper Vale gallery",
          "acceptance.test_matched_stage_proofs.MatchedStageProofs.test_matched_processing_and_delivered_sheets")

    oracles = ROOT / "fixtures/oracles"
    masked = (oracles / "s13-masked.json").is_file()
    practice = (oracles / "s13-practice.json").is_file()
    allow(not masked, "Private masked roster",
          "acceptance.test_pilot_masking.MaskedHoldouts.test_balanced_rehearsal_has_one_task_per_source_and_no_answers_in_intake",
          "acceptance.test_pilot_masking.MaskedHoldouts.test_wrong_key_repeated_area_and_roster_change_fail")
    allow(not masked, "Requires the private S13 rehearsal roster",
          "test_pilot.PilotTests.test_answer_join_rejects_stale_or_incomplete_controls",
          "test_pilot.PilotTests.test_avoids_familiarity_and_balances_task_practice",
          "test_pilot.PilotTests.test_closed_public_projection",
          "test_pilot.PilotTests.test_counterbalanced_replay",
          "test_pilot.PilotTests.test_halt_is_durable_and_no_export_or_next_job_follows",
          "test_pilot.PilotTests.test_legacy_pair_rotation",
          "test_pilot.PilotTests.test_no_implicit_conditions_or_recruitment",
          "test_pilot.PilotTests.test_unverified_or_failed_gates_abort")
    if masked:
        # With the class enabled, unittest evaluates two method-level guards.
        allow(not (oracles / "s13.json").is_file(), "Legacy holdouts", "test_pilot.PilotTests.test_legacy_pair_rotation")
        allow(not practice, "Practice roster", "test_pilot.PilotTests.test_halt_is_durable_and_no_export_or_next_job_follows")
    allow(not practice, "Private practice roster",
          "acceptance.test_pilot_editions.PracticeExamples.test_examples_are_separate_and_the_intake_excludes_the_answer",
          "acceptance.test_pilot_editions.PracticeExamples.test_wrong_answer_or_reused_geography_is_rejected")
    allow(not (masked and practice), "Private guided pilot rosters",
          "test_pilot_factors.PipelineTests.test_version_five_freezes_main_and_teaching_artwork",
          "test_pilot_compositions.LayoutTests.test_every_approved_map_matches_its_assignment")
    allow(not (masked and practice), "Private guided pilot inputs",
          "test_guided_pilot.GuidedPilotTests.test_only_examples_receive_feedback",
          "test_guided_pilot.GuidedPilotTests.test_practice_cannot_change_denominators_or_replace_a_scored_answer")
    return policy


def test_ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from test_ids(item)
        else:
            yield item.id()


def child(suite, module, report):
    sys.path.insert(0, suite)
    sys.path.insert(1, str(ROOT))
    tests = unittest.defaultTestLoader.loadTestsFromName(module)
    discovered = list(test_ids(tests))  # unittest consumes the suite during execution
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    Path(report).write_text(json.dumps(dict(
        discovered=discovered, ran=result.testsRun, skipped=[(test.id(), reason) for test, reason in result.skipped])))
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
    result = json.loads(report.read_bytes()) if report.exists() else dict(discovered=[], ran=0, skipped=[])
    # A killed child can exit without output. An early exit can even return zero
    # without writing a report. Neither is a successful test file.
    total = len(result["discovered"])
    failed = bool(run.returncode or not total or result["ran"] != total)
    print(f"{'FAILED' if failed else 'ok':6} {time.monotonic()-start:6.1f}s  {result['ran']:3} tests  {module}",
          flush=True)
    output = f"{run.stdout}\nChild exited with status {run.returncode}, ran {result['ran']} of {total} discovered tests"
    return dict(result, module=module, failed=failed, output=output if failed else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", action="store_true", help="Create synthetic runs and use Chromium")
    parser.add_argument("--strict", action="store_true", help="Fail when a test outside the expected list is skipped")
    parser.add_argument("--require-all", action="store_true", help="Apply --strict and fail on any skipped test")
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
        files = []
        for suite in SUITES:
            paths = list(suite.rglob("test_*.py"))
            if not paths:
                raise SystemExit(f"No test files in {suite}")
            files.extend((suite, path) for path in paths)
        files.sort(key=lambda item: item[1].stat().st_size, reverse=True)  # Long files first
        results = list(pool.map(lambda item: check(*item, env, folder), files))
    failed = [r for r in results if r["failed"]]
    for item in failed:
        print(f"\n===== {item['module']}\n{item['output']}")
    skipped = [entry for r in results for entry in r["skipped"]]
    print(f"\n{sum(r['ran'] for r in results)} tests, {len(failed)} failed files, {len(skipped)} skipped")
    for name, reason in skipped:
        print(f"  skipped {name}: {reason}")
    if args.strict or args.require_all:
        policy = skip_policy(env)
        missing = policy.keys() - {name for r in results for name in r["discovered"]}
        surprises = [name for name, reason in skipped
                     if args.require_all or policy.get(name) is None or policy[name] != reason]
        if missing:
            print("\nMissing tests from the strict policy:")
            print("\n".join("  " + name for name in sorted(missing)))
        if surprises:
            print("\nUnexpected skips:")
            print("\n".join("  " + name for name in surprises))
        if missing or surprises:
            sys.exit(1)
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
