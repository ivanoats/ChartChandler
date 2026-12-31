"""Exercise the parallel runner with throwaway unittest files."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import run_tests


class SkipPolicyTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.suite = self.root / "tests"
        self.suite.mkdir()
        self.enterContext(patch.object(run_tests, "SUITES", (self.suite,)))
        self.enterContext(patch.object(run_tests, "ROOT", self.root))
        self.enterContext(patch.object(run_tests, "FONTS", self.root))
        self.enterContext(patch.object(run_tests, "POPPLER", self.root / "pdftoppm"))
        self.enterContext(patch.dict(os.environ, CHART_CHANDLER_NATIVE="0"))

    def check_result(self, source, *, success=False, strict=True):
        (self.suite / "test_standalone.py").write_text(source)
        args = ["run_tests.py", "--strict"] if strict else ["run_tests.py"]
        with patch.object(sys, "argv", args), redirect_stdout(StringIO()) as log, self.assertRaises(SystemExit) as exit:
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
        for change in (source.replace("sheet", "sheet_extra"),
                       source.replace("sheet", "other"),
                       source.replace("opt in to native rendering", "unrelated failure")):
            self.assertIn("Unexpected skips", self.check_result(change))
            self.assertIn("1 skipped", self.check_result(change, strict=False, success=True))
        with patch.dict(os.environ, CHART_CHANDLER_NATIVE="1"):
            self.assertIn("Unexpected skips", self.check_result(source))

    def test_enabled_inputs_remove_the_matching_exemptions(self):
        env = dict(CHART_CHANDLER_NATIVE="1", CHART_PRINT_RUNS="print", CHART_WEB_RUNS="web",
                   CHART_PENDING_PRINT_RUNS="print", CHART_PENDING_WEB_RUNS="web",
                   CHART_S13_TRIAL_RUNS="study", CHART_S13_ATTACHMENT_RUNS="labels", CHART_S13_STAGE_PROOFS="proofs")
        oracles = self.root / "fixtures/oracles"
        oracles.mkdir(parents=True)
        (oracles / "s13-masked.json").touch()
        expected = run_tests.expected_skips(env)
        self.assertEqual(expected["test_pilot.PilotTests.test_legacy_pair_rotation"], "Legacy holdouts")
        self.assertEqual(expected["test_pilot.PilotTests.test_halt_is_durable_and_no_export_or_next_job_follows"],
                         "Practice roster")
        for path in (oracles / "s13.json", oracles / "s13-practice.json",
                     self.root / "Arial Bold.ttf", self.root / "Trebuchet MS Bold.ttf", self.root / "pdftoppm"):
            path.touch()
        self.assertEqual(run_tests.expected_skips(env), {})

    def test_empty_file_and_silent_early_exits_fail(self):
        for source in ("", "import os; os._exit(0)", "import os; os._exit(3)"):
            with self.subTest(source=source):
                self.assertIn("1 failed files", self.check_result(source))
