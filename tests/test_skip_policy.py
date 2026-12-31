"""Exercise the parallel runner with throwaway unittest files."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.renderers.print import editions, poppler
from scripts import run_tests

NATIVE = "test_standalone.Standalone.test_native_sheet"


class SkipPolicyTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.suite = self.root / "tests"
        self.suite.mkdir()
        self.enterContext(patch.object(run_tests, "SUITES", (self.suite,)))
        self.enterContext(patch.object(run_tests, "ROOT", self.root))
        self.enterContext(patch.object(editions, "FONT_DIR", self.root))
        self.enterContext(patch.object(poppler, "_BINARY", self.root / "pdftoppm"))
        self.enterContext(patch.dict(os.environ, CHART_CHANDLER_NATIVE="0"))

    def check_result(self, source, *, success=False, mode="--strict", required=(NATIVE,)):
        (self.suite / "test_standalone.py").write_text(source)
        args = ["run_tests.py", mode] if mode else ["run_tests.py"]
        policy = run_tests.skip_policy(os.environ)
        with (patch.object(sys, "argv", args), redirect_stdout(StringIO()) as log,
              patch.object(run_tests, "skip_policy", return_value={key: policy[key] for key in required}),
              self.assertRaises(SystemExit) as exit):
            run_tests.main()
        self.assertEqual(exit.exception.code, 0 if success else 1, log.getvalue())
        return log.getvalue()

    def test_only_exact_unrequested_optional_test_and_reason_are_allowed(self):
        source = """import unittest
class Standalone(unittest.TestCase):
    @unittest.skip("opt in to native rendering")
    def test_native_sheet(self): pass
"""
        self.check_result(source, success=True)
        self.assertIn("Unexpected skips", self.check_result(source, mode="--require-all"))
        for change in (source.replace("sheet", "sheet_extra"),
                       source.replace("sheet", "other"),
                       source.replace("opt in to native rendering", "unrelated failure")):
            self.assertIn("Unexpected skips", self.check_result(change))
            self.assertIn("1 skipped", self.check_result(change, mode=None, success=True))
        with patch.dict(os.environ, CHART_CHANDLER_NATIVE="1"):
            self.assertIn("Unexpected skips", self.check_result(source))

    def test_enabled_inputs_remove_the_matching_exemptions(self):
        env = dict(CHART_CHANDLER_NATIVE="1", CHART_PRINT_RUNS="print", CHART_WEB_RUNS="web",
                   CHART_PENDING_PRINT_RUNS="print", CHART_PENDING_WEB_RUNS="web",
                   CHART_S13_TRIAL_RUNS="study", CHART_S13_ATTACHMENT_RUNS="labels", CHART_S13_STAGE_PROOFS="proofs")
        oracles = self.root / "fixtures/oracles"
        oracles.mkdir(parents=True)
        (oracles / "s13-masked.json").touch()
        expected = run_tests.skip_policy(env)
        self.assertEqual(expected["test_pilot.PilotTests.test_legacy_pair_rotation"], "Legacy holdouts")
        self.assertEqual(expected["test_pilot.PilotTests.test_halt_is_durable_and_no_export_or_next_job_follows"],
                         "Practice roster")
        for path in (oracles / "s13.json", oracles / "s13-practice.json",
                     self.root / "Arial Bold.ttf", self.root / "Trebuchet MS Bold.ttf", self.root / "pdftoppm"):
            path.touch()
        enabled = run_tests.skip_policy(env)
        self.assertEqual(expected.keys(), enabled.keys())
        self.assertTrue(all(reason is None for reason in enabled.values()))

    def test_unskipped_sibling_cannot_hide_deleted_tests(self):
        source = """import unittest
class Standalone(unittest.TestCase):
    def test_native_sheet(self): pass
"""
        self.check_result(source, success=True, mode="--require-all")
        for mode in ("--strict", "--require-all"):
            self.assertIn(NATIVE, self.check_result(source.replace("sheet", "renamed"), mode=mode))
            self.assertIn(run_tests.REQUIRED_ATLAS,
                          self.check_result(source, mode=mode, required=(NATIVE, run_tests.REQUIRED_ATLAS)))

    def test_required_atlas_cannot_skip_for_missing_trials(self):
        package = self.suite / "acceptance"
        package.mkdir()
        (package / "__init__.py").touch()
        (package / "test_atlas_portability.py").write_text("""import unittest
class AtlasPortability(unittest.TestCase):
    @unittest.skip("Needs completed public atlas trials")
    def test_clean_and_recovered_atlases(self): pass
""")
        source = """import unittest
class Standalone(unittest.TestCase):
    def test_native_sheet(self): pass
"""
        log = self.check_result(source, required=(NATIVE, run_tests.REQUIRED_ATLAS))
        self.assertIn("Unexpected skips:\n  " + run_tests.REQUIRED_ATLAS, log)
        self.assertNotIn("Missing tests", log)

    def test_early_stop_after_a_passing_test_fails(self):
        source = """import unittest
class Standalone(unittest.TestCase):
    def run(self, result):
        super().run(result)
        result.stop()
    def test_native_sheet(self): pass
    def test_second(self): pass
"""
        self.assertIn("ran 1 of 2 discovered tests", self.check_result(source))

    def test_directory_cannot_satisfy_a_file_prerequisite(self):
        poppler._BINARY.mkdir()
        (editions.FONT_DIR / "Trebuchet MS Bold.ttf").touch()
        policy = run_tests.skip_policy({})
        self.assertIn("Requires local pdftoppm", policy.values())
        self.assertIn("Optional local Poppler build and Field typeface", policy.values())

    def test_empty_file_and_silent_early_exits_fail(self):
        for source in ("", "import os; os._exit(0)", "import os; os._exit(3)"):
            with self.subTest(source=source):
                self.assertIn("1 failed files", self.check_result(source))
