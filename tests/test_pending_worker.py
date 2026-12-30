"""Integration policy and lossless review copies for the active synthetic worker."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate.review import _binding
from chart_chandler.pending import _stamp
from chart_chandler.records import copy_pending
from chart_chandler.runner import PENDING_VERSION
from chart_chandler.workflow import Factory
from scripts.benchmark_records import project


class WorkerPolicyTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.factory = Factory(self.root)
        self.spec = dict(json.loads((ROOT/"examples/fictional-web.json").read_bytes()), status="draft")

    def approval(self, spec, reviewer="TEST DOUBLE · synthetic benchmark only"):
        draft = self.factory.store.create(spec)
        return self.factory.authority.approve(draft["id"], draft["spec_sha256"], reviewer)

    def test_new_execution_is_explicit_and_limited_to_pinned_cases(self):
        for spec, reviewer in ((self.spec, "test operator"),
                               (dict(self.spec, purpose="Altered task"), "TEST DOUBLE · synthetic benchmark only")):
            with self.assertRaisesRegex(ValueError, "isolated"):
                self.factory.enqueue(self.approval(spec, reviewer)["id"], pending=True)
        self.assertEqual(self.factory.jobs.recent(), [])
        approved = self.approval(self.spec)
        job = self.factory.enqueue(approved["id"])
        self.assertEqual(self.factory.jobs.version(job), "factory-0.3.1")
        pending = self.factory.enqueue(approved["id"], pending=True)
        self.assertEqual(self.factory.jobs.version(pending), PENDING_VERSION)
        with self.factory.store.connect() as db:
            db.execute("DELETE FROM approvals")
        self.assertEqual(self.factory.work(pending)["outputs"], {})

    def test_future_approval_never_advances_the_clock(self):
        future = datetime.now(timezone.utc) + timedelta(hours=1)
        with self.assertRaisesRegex(ValueError, "future"):
            _stamp(dict(approved_at=future.isoformat()))

    def test_invalid_selection_never_reaches_renderer(self):
        job = self.factory.enqueue(self.approval(self.spec)["id"], pending=True)
        with patch("chart_chandler.pending.select", return_value={}), patch("chart_chandler.workflow.web_bundle") as web:
            state = self.factory.work(job)
        self.assertEqual(state["state"], "BLOCKED")
        self.assertEqual(list(state["outputs"]), ["source", "design"])
        web.assert_not_called()


@skipUnless(os.getenv("CHART_PENDING_PRINT_RUNS") and os.getenv("CHART_PENDING_WEB_RUNS"),
            "Needs active print and web jobs")
class PendingCopyTests(TestCase):
    def test_export_preserves_original_records_and_detects_wrong_binding(self):
        roots = {m: Path(os.environ[f"CHART_PENDING_{m.upper()}_RUNS"]) for m in ("print", "web")}
        jobs, _ = _binding(roots["print"], roots["web"])
        with TemporaryDirectory() as tmp:
            for binding in jobs:
                root, dest = roots[binding["medium"]], Path(tmp)/binding["id"]
                result = project(root, binding, dest, "invalid replacement timestamp")
                self.assertEqual(len(result["records"]), 8)
                for name, expected in result["records"].items():
                    path, = (root/binding["id"]/"attempts").glob("*/artifacts/"+name+".json")
                    copied = (dest/path.name).read_bytes()
                    self.assertEqual(path.read_bytes(), copied)
                    self.assertEqual(digest(json.loads(copied)), expected)
                with self.assertRaisesRegex(ValueError, "binding"):
                    copy_pending(root, dict(binding, pending={}), dest/"changed")
