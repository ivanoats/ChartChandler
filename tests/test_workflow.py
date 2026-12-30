import json
import tempfile
import unittest
from pathlib import Path

from chart_chandler.contracts import ROOT
from chart_chandler.data import safe_read
from chart_chandler.runner import Blocked
from chart_chandler.workflow import Factory


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.factory = Factory(self.root)
        self.spec = dict(json.loads((ROOT / "examples/fictional-web.json").read_bytes()),status="draft")

    def test_no_job_from_a_status_string(self):
        with self.assertRaises(ValueError):
            self.factory.store.create(dict(self.spec, status="approved"))
        with self.assertRaises(ValueError):
            self.factory.enqueue(self.factory.store.create(self.spec)["id"])
        self.assertEqual(self.factory.jobs.recent(), [])

    def test_refuse_mutated_approval_on_resume(self):
        entry = self.factory.store.create(self.spec)
        approval = self.factory.authority.approve(entry["id"], entry["spec_sha256"], "test")
        job = self.factory.enqueue(approval["id"])
        with self.factory.store.connect() as db:
            db.execute("DELETE FROM approvals")
        state = self.factory.work(job)
        self.assertEqual(state["state"], "BLOCKED")
        self.assertFalse(state["outputs"])

    def test_policy_precedes_read(self):
        for unsafe in ("../AGENTS.md", "/etc/passwd", "https://example.invalid", "file:///etc/hosts"):
            with self.assertRaises(ValueError):
                safe_read(ROOT, unsafe)

    def test_preview_is_bound_to_checkpoint(self):
        runner = self.factory.jobs
        job = runner.enqueue(self.spec, {"max_cost_usd": 0})
        def save(spec, inputs, output):
            (output/"map.png").write_bytes(b"proof")
        stages = dict(source=save,design=save,render=save,evaluate=lambda *args: {})
        state = runner.run(job, stages, verify=lambda *args: True)
        self.assertEqual(state["state"],"BLOCKED")
        self.assertEqual(runner.artifact(job,"render","map.png"), b"proof")
        with self.assertRaises(KeyError):
            runner.artifact(job,"render","../spec.json")
        (self.root/state["outputs"]["render"]/"map.png").write_bytes(b"tampered")
        with self.assertRaises(Blocked):
            runner.artifact(job,"render","map.png")
