"""Exercise the documented proposal check without a browser, server, or registry."""
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path("scripts/verify_setup.py")
BRIEF = Path("examples/intake/workshop.json")


class QuickstartTests(TestCase):
    def verify(self, script):
        with TemporaryDirectory() as tmp:
            # Keep the checkout, output folder and installed environment distinct.
            env = dict(PATH=str(Path(sys.executable).parent), HOME=tmp, TMPDIR=tmp,
                       CHART_CHANDLER_ROOT=tmp, UV_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
            result = subprocess.run([sys.executable, str(script)], cwd=tmp, env=env,
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(list(Path(tmp).iterdir()), [], "Setup left files in the caller's directory")
            return result

    def test_installed_cli_checks_both_workshop_budgets(self):
        result = self.verify(ROOT / SCRIPT)
        self.assertEqual(result.returncode, 0, result.stderr)
        for expected in ("Juniper Wash", "2 sheets at 1:30,000", "1 sheet at 1:40,000",
                         "Setup verified. No map was approved or rendered."):
            self.assertIn(expected, result.stdout)

    def test_different_valid_proposal_is_not_a_successful_setup_check(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / SCRIPT).parent.mkdir()
            (root / BRIEF).parent.mkdir(parents=True)
            copyfile(ROOT / SCRIPT, root / SCRIPT)
            # Copper Vale also produces valid proposals, but at different scales.
            brief = json.loads((ROOT / BRIEF).read_bytes())
            brief["geography"]["source"] = "copper-vale"
            (root / BRIEF).write_text(json.dumps(brief))
            result = self.verify(root / SCRIPT)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Setup verification failed", result.stderr)
            self.assertIn("unexpected Juniper Wash proposal", result.stderr)
            self.assertNotIn("Setup verified", result.stdout)
