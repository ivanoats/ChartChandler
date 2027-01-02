"""Exercise the operator boundary against disposable, interrupted enqueues."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import cli
from chart_chandler.runner import Runner
from chart_chandler.runner.maintenance import prune


class Cleanup(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.runs = self.root / "runs"
        self.enterContext(patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.root)))

    def command(self, *args, code=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch.object(sys, "argv", ["chart-chandler", "prune", *args]):
            self.assertEqual(cli.main(), code, err.getvalue())
        if code == 0:
            return json.loads(out.getvalue())
        self.assertIn("prune refused", err.getvalue())

    def test_missing_root_is_not_initialized(self):
        self.command(code=2)
        self.assertFalse(self.runs.exists())

    def test_crashed_enqueue_requires_an_exact_current_preview(self):
        runner = Runner(self.runs)
        spec = dict(synthetic=True, limits=dict(max_cost_usd=0, max_runtime_seconds=10))
        grant = dict(max_cost_usd=0)
        kept = runner.enqueue(spec, grant)
        runner.cancel(kept)
        before = runner.path.read_bytes()

        def interrupt():
            with self.assertRaises(BlockingIOError):
                prune(self.runs)
            raise InterruptedError

        with patch.object(runner, "_transaction", interrupt), self.assertRaises(InterruptedError):
            runner.enqueue(spec, grant)
        initial = self.command()
        self.assertTrue(initial["dry_run"])
        self.assertEqual(len(initial["orphans"]), 1)
        orphan = self.runs / initial["orphans"][0]["id"]
        self.assertGreater(initial["bytes"], 0)
        self.assertEqual(runner.path.read_bytes(), before)
        (orphan / "spec.json").write_bytes(b"{}")
        self.command("--confirm", initial["pin"], code=2)
        self.assertTrue(orphan.exists())
        result = self.command("--confirm", self.command()["pin"])
        self.assertEqual(result["removed"], [orphan.name])
        self.assertFalse(orphan.exists())
        self.assertTrue((self.runs / kept / "spec.json").is_file())
        self.assertEqual(runner.path.read_bytes(), before)
        self.assertFalse((self.runs / "drafts.sqlite3").exists())
