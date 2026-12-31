"""Exercise the documented proposal check without a browser, server, or registry."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import verify_setup

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/verify_setup.py"
BRIEF = ROOT / "examples/intake/workshop.json"


class QuickstartTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def test_installed_cli_checks_both_workshop_budgets(self):
        # Keep the checkout, output folder and installed environment distinct.
        tmp = str(self.folder)
        env = dict(PATH=str(Path(sys.executable).parent), HOME=tmp, TMPDIR=tmp,
                   CHART_CHANDLER_ROOT=tmp, UV_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp, env=env,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.folder.iterdir()), [], "Setup left files in the caller's directory")
        for expected in ("Juniper Wash", "2 sheets at 1:30,000", "1 sheet at 1:40,000",
                         "Setup verified. No map was approved or rendered."):
            self.assertIn(expected, result.stdout)

    def test_different_valid_proposal_is_not_a_successful_setup_check(self):
        # Copper Vale also produces valid proposals, but at different scales.
        brief = json.loads(BRIEF.read_bytes())
        brief["geography"]["source"] = "copper-vale"
        path = self.folder / "workshop.json"
        path.write_text(json.dumps(brief))
        with patch.object(verify_setup, "BRIEF", path), self.assertRaisesRegex(ValueError, "unexpected Juniper Wash"):
            verify_setup.main()

    def test_wrong_python_is_rejected_before_running_cli(self):
        with patch("platform.python_version", return_value="3.10.0"), self.assertRaisesRegex(ValueError, "Python"):
            verify_setup.verify_environment()

    def test_same_python_from_another_environment_is_rejected(self):
        with patch.object(sys, "prefix", str(self.folder)), self.assertRaisesRegex(ValueError, "checkout"):
            verify_setup.verify_environment()

    def test_missing_entrypoint_reports_how_to_install(self):
        with patch.object(verify_setup, "CLI", self.folder / "missing"), self.assertRaisesRegex(ValueError, "uv sync"):
            verify_setup.main()

    def test_cli_failure_preserves_only_bounded_stderr_tail(self):
        tail = b"failed to read workshop".rjust(400, b".")
        error = b"earlier message|" + tail
        reply = subprocess.CompletedProcess([], 1, b"", error)
        with (patch("subprocess.run", return_value=reply),
              self.assertRaisesRegex(ValueError, "failed to read workshop") as exc):
            verify_setup.check(self.folder, BRIEF, 2, 30000)
        self.assertNotIn("|", str(exc.exception))

    def test_timeout_exits_with_setup_diagnostic(self):
        timeout = subprocess.TimeoutExpired("chart-chandler", 60)
        with patch("subprocess.run", side_effect=timeout), self.assertRaises(SystemExit) as exc:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        self.assertIn("Setup verification failed", str(exc.exception))
        self.assertIn("timed out", str(exc.exception))

    def test_json_count_and_html_scale_are_checked_separately(self):
        proposal = dict(status="proposed", answers=dict(geography=dict(source="juniper-wash"), page_budget=2),
                        design=dict(medium="both", page_count=2, scale=30000, pages=[dict(scale=30000)]*2))
        for count, scale, reason in [(1, "1:30,000", "unexpected Juniper Wash"), (2, "1:40,000", "HTML review")]:
            with self.subTest(count=count, scale=scale):
                proposal["design"]["page_count"] = count
                reply = subprocess.CompletedProcess([], 0, json.dumps(proposal).encode())
                (self.folder / "review-2.html").write_text(
                    '<h1>Juniper Wash</h1><svg role="img"></svg>For review only'
                    f'<dt>Sheets</dt><dd>2</dd><dt>Reference scale</dt><dd>{scale}</dd>')
                with patch("subprocess.run", return_value=reply), self.assertRaisesRegex(ValueError, reason):
                    verify_setup.check(self.folder, BRIEF, 2, 30000)
