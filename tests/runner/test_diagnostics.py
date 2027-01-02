"""Check terminal exceptions without turning a policy stop into a worker fault."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from chart_chandler.runner import AGENT_STAGES, AGENT_VERSION, Busy, Runner, diagnostics
from tests.runner.test_runner import APPROVAL, ROOT, report, stage, stages, verify


class WorkerDiagnostics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = json.loads((ROOT / "examples/synthetic-print.json").read_text())
        self.worker = Runner(self.root)

    def test_each_callback_and_final_verification(self):
        class PrivateError(RuntimeError):
            def __str__(self):
                raise AssertionError("never format raw exceptions")

        def fail(*args, **kwargs):
            raise PrivateError("file contents", str(self.root)) from ValueError("credential")

        def copy(spec, inputs, output, **kwargs):
            stage(spec, inputs, output)

        for name in (*AGENT_STAGES, "verification"):
            with self.subTest(name=name):
                job = self.worker.enqueue(self.spec, APPROVAL, version=AGENT_VERSION)
                callbacks = dict.fromkeys(AGENT_STAGES, copy)
                callbacks["evaluate"] = report
                if name != "verification":
                    callbacks[name] = fail
                result = self.worker.run(job, callbacks, verify=verify, version=AGENT_VERSION,
                                         verify_evidence=fail, repair=fail)
                self.assertEqual(result["state"], "FAILED")
                failure = result["failure"]
                self.assertEqual(failure["stage"], name)
                self.assertEqual(failure["type"], "RuntimeError")
                events = self.worker.events(job)
                self.assertEqual(events[-1]["failure"], failure)
                self.assertNotIn("traceback", json.dumps([events, result]))
                file = self.root / job / failure["diagnostic"]
                self.assertEqual(file.stat().st_mode & 0o777, 0o600)
                private = json.loads(file.read_bytes())
                self.assertTrue(private.pop("traceback"))
                self.assertEqual(private["message"], failure["message"])
                for secret in ("PrivateError", "file contents", str(self.root), "credential"):
                    self.assertNotIn(secret, file.read_text() + json.dumps([events, result]))

    def test_correction_failure_and_later_commit_have_distinct_stages(self):
        def failed_check(*args):
            result = report(*args)
            result["accepted"] = False
            result["checks"][0]["verdict"] = "fail"
            return result

        def fail(*args):
            raise RuntimeError("repair failed")

        job = self.worker.enqueue(self.spec, APPROVAL)
        result = self.worker.run(job, stages(evaluate=failed_check), verify=verify, repair=fail)
        self.assertEqual(result["failure"]["stage"], "repair")
        for evaluate in (report, failed_check):
            job = self.worker.enqueue(self.spec, APPROVAL)
            with patch("chart_chandler.runner._Attempt._complete", side_effect=RuntimeError):
                result = self.worker.run(job, stages(evaluate=evaluate), verify=verify, repair=lambda *_: None)
            self.assertEqual(result["failure"]["stage"], "verification")

    def test_replay_and_plain_review_stop(self):
        job = self.worker.enqueue(self.spec, APPROVAL)
        status = self.worker.run(job, stages(), verify=lambda *_: False)
        self.assertEqual(status["failure"]["message"], "input or approval mismatch")
        self.assertEqual(status["failure"]["stage"], "validation")
        self.assertEqual(Runner(self.root).run(job, stages(), verify=verify), status)
        self.assertEqual(len(list((self.root / job).glob("failure-*.json"))), 1)
        job = self.worker.enqueue(self.spec, APPROVAL)
        review = self.worker.run(job, stages(evaluate=lambda *_: {}), verify=verify)
        self.assertEqual(review["state"], "BLOCKED")
        self.assertNotIn("failure", review)

    def test_unsafe_directory_cannot_redirect_diagnostics(self):
        job = self.worker.enqueue(self.spec, APPROVAL)
        actual = (self.root / job).rename(self.root / "other")
        (self.root / job).symlink_to(actual, target_is_directory=True)
        result = self.worker.run(job, stages(), verify=verify)
        self.assertEqual(result["failure"]["message"], "symlink")
        self.assertIsNone(result["failure"]["diagnostic"])
        self.assertFalse(list(actual.glob("failure-*")))

    def test_cannot_replace_existing_file(self):
        job = self.worker.enqueue(self.spec, APPROVAL)
        target = self.root / "unrelated"
        target.write_text("unchanged")
        with patch.object(diagnostics, "uuid4") as uid:
            uid.return_value.hex = "a" * 32
            (self.root / job / f"failure-{'a' * 32}.json").symlink_to(target)
            result = self.worker.run(job, stages(), verify=lambda *_: False)
        self.assertEqual(target.read_text(), "unchanged")
        self.assertIsNone(result["failure"]["diagnostic"])

    def test_expiry_during_private_write_leaves_no_terminal_event(self):
        job = self.worker.enqueue(self.spec, APPROVAL)

        def expire(*args):
            with self.worker._transaction() as db:
                db.execute("UPDATE jobs SET expires=0 WHERE id=?", (job,))

        with patch.object(diagnostics, "_save", expire), self.assertRaises(Busy):
            self.worker.run(job, stages(), verify=lambda *_: False)
        self.assertNotIn("failure", self.worker.status(job))
        self.assertEqual(self.worker.run(job, stages(), verify=verify)["state"], "PACKAGED")

    def test_invalid_diagnostic_details_never_return_the_payload(self):
        for raw in ("private", '{"type":"private"}', 'null', "[]"):
            self.assertEqual(diagnostics.event(dict(detail="failure-v1:" + raw)),
                             dict(detail="Unreadable worker diagnostic"))

    def test_orphan_file_limit_preserves_first_failure_reason(self):
        job = self.worker.enqueue(self.spec, APPROVAL)
        for i in range(8):
            (self.root / job / f"failure-{i}.json").touch()
        result = self.worker.run(job, stages(), verify=lambda *_: False)
        self.assertIsNone(result["failure"]["diagnostic"])
        self.assertEqual(result["failure"]["message"], "input or approval mismatch")
