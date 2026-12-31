"""Exercise local adapters only. A test double supplies independent QA responses."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from chart_chandler import workspace
from chart_chandler.runner import Blocked, Busy, Runner, TransientError, wait_process

ROOT = Path(__file__).resolve().parents[2]
APPROVAL = {"test_double": "owner decision", "max_cost_usd": 0}


def verify(spec, approval):
    return approval == APPROVAL


def stage(spec, inputs, output):
    (output / "sample.txt").write_text("synthetic")


def report(spec, inputs, output):
    return {"accepted": True, "version": "0.1", "checks": [
        {"id": key, "severity": "blocking", "verdict": "pass", "observation": "test double",
         "expected": "mock", "evidence": "sample.txt", "tolerance": "exact"}
        for key in spec["acceptance_checks"]]}


def stages(**overrides):
    return {"source": stage, "design": stage, "render": stage, "evaluate": report, **overrides}


def crash_worker(root, job, moment):
    def render(spec, inputs, output):
        (root / "render-called").touch(exist_ok=False)
        stage(spec, inputs, output)

    original = Path.rename

    def crash_at_rename(source, target):
        if (root / "render-called").exists():
            if moment == "after":
                original(source, target)
            os._exit(42)
        return original(source, target)

    Path.rename = crash_at_rename
    Runner(root).run(job, stages(render=render), verify=verify)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.spec = json.loads((ROOT / "examples/synthetic-print.json").read_text())
        self.worker = Runner(self.root)

    def enqueue(self):
        return self.worker.enqueue(self.spec, APPROVAL)

    def run_job(self, job, **overrides):
        return self.worker.run(job, stages(**overrides), verify=verify)

    def test_callbacks_cursor_and_terminal_replay(self):
        job = self.enqueue()

        def render(spec, inputs, output):
            self.assertEqual(set(inputs), {"source", "design"})
            self.assertEqual((inputs["design"] / "sample.txt").read_text(), "synthetic")
            stage(spec, inputs, output)

        result = self.run_job(job, render=render)
        self.assertEqual(result["state"], "PACKAGED")
        events = self.worker.events(job)
        self.assertEqual(self.worker.events(job, after=events[2]["id"]), events[3:])
        self.assertEqual([e["state"] for e in events[-2:]], ["ACCEPTED", "PACKAGED"])
        self.assertEqual(self.run_job(job, source=None), result)
        self.assertEqual(self.worker.events(job), events)
        with self.assertRaises(KeyError):
            self.worker.events("../escape")

    def test_installed_web_guard_creates_no_job_or_lease(self):
        self.spec["medium"] = "web"
        before = set(self.root.iterdir())
        with patch.object(workspace, "INSTALLED", True), self.assertRaisesRegex(ValueError, "source checkout"):
            self.enqueue()
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.worker.recent(), [])

        job = self.enqueue()
        with self.worker._read() as db:
            original = dict(self.worker._row(db, job))
        events = self.worker.events(job)
        with patch.object(workspace, "INSTALLED", True), self.assertRaisesRegex(ValueError, "source checkout"):
            self.run_job(job)
        with self.worker._read() as db:
            self.assertEqual(dict(self.worker._row(db, job)), original)
        self.assertEqual(self.worker.events(job), events)

        # An ordinary checkout can still run the job. A terminal read needs no web assets.
        result = self.run_job(job)
        self.assertEqual(result["state"], "PACKAGED")
        events = self.worker.events(job)
        with patch.object(workspace, "INSTALLED", True):
            self.assertEqual(self.run_job(job), result)
            self.assertEqual(self.worker.events(job), events)
            self.spec["medium"] = "print"
            self.assertEqual(self.run_job(self.enqueue())["state"], "PACKAGED")

    def test_installed_guard_authenticates_input_before_parsing(self):
        job = self.enqueue()
        path = self.root / job / "spec.json"
        path.write_bytes(b"invalid JSON")
        with patch.object(workspace, "INSTALLED", True), self.assertRaisesRegex(Blocked, "digest mismatch"):
            self.run_job(job)
        target = path.rename(path.with_suffix(".saved"))
        path.symlink_to(target)
        with patch.object(workspace, "INSTALLED", True), self.assertRaisesRegex(Blocked, "symlink"):
            self.run_job(job)
        self.assertEqual(self.worker.status(job)["state"], "APPROVED")
        self.assertEqual(len(self.worker.events(job)), 1)

    def test_missing_auth_or_budget(self):
        for approval in (None, {}, {"max_cost_usd": 1}):
            with self.assertRaises(Blocked):
                self.worker.enqueue(self.spec, approval)
        for cost in (None, -1, 1, float("nan")):
            self.spec["limits"]["max_cost_usd"] = cost
            with self.assertRaises(Blocked):
                self.enqueue()

    def test_invalid_approval_or_adapter(self):
        for kwargs in ({"verify": lambda s, a: False}, {"verify": verify, "version": "changed"}):
            result = self.worker.run(self.enqueue(), {}, **kwargs)
            self.assertEqual(result["state"], "BLOCKED")
            self.assertFalse(result["outputs"])

    def test_snapshot_tamper(self):
        for name in ("approval", "spec"):
            job = self.enqueue()
            (self.root / job / f"{name}.json").write_text("{}")
            self.assertEqual(self.run_job(job)["state"], "BLOCKED")

    def test_forged_qa_never_packages(self):
        def fake(mutate):
            def callback(*args):
                r = report(*args)
                mutate(r["checks"])
                return r
            return callback

        for modify in (
            lambda c: c.clear(),
            lambda c: c.pop(),
            lambda c: c.append(c[0]),
            lambda c: c[0].update(verdict="fail"),
            lambda c: c[0].update(verdict="not_applicable"),
            lambda c: c[0].update(verdict="unverified"),
            lambda c: c[0].update(severity="advisory"),
            lambda c: c[0].update(evidence=" "),
            lambda c: c.append(dict(c[0], id="optional", verdict="fail")),
        ):
            job = self.enqueue()
            result = self.run_job(job, evaluate=fake(modify))
            self.assertEqual(result["state"], "BLOCKED")
            self.assertTrue((self.root / result["outputs"]["evaluate"] / "evaluation.json").exists())
            self.assertNotIn("ACCEPTED", {e["state"] for e in self.worker.events(job)})

    def test_withdrawn_approval_blocks_packaging(self):
        checks = iter((True, False))
        result = self.worker.run(self.enqueue(), stages(), verify=lambda *args: next(checks))
        self.assertEqual(result["state"], "BLOCKED")
        self.assertIn("evaluate", result["outputs"])

    def test_changed_candidate_invalidates_qa(self):
        def mutate(spec, inputs, output):
            (inputs["render"] / "sample.txt").write_text("replaced")
            return report(spec, inputs, output)
        self.assertEqual(self.run_job(self.enqueue(), evaluate=mutate)["state"], "BLOCKED")

    def test_symlinks_denied(self):
        def link(spec, inputs, output):
            (output / "escape").symlink_to(self.root)
        self.assertEqual(self.run_job(self.enqueue(), source=link)["state"], "BLOCKED")

    def test_retry_current_stage_only(self):
        count = 0

        def render(spec, inputs, output):
            nonlocal count
            count += 1
            if count == 1:
                raise TransientError()
            stage(spec, inputs, output)

        result = self.run_job(self.enqueue(), render=render)
        self.assertEqual(result["repairs"], {"render": 1})
        self.assertEqual(result["state"], "PACKAGED")

    def test_per_stage_and_total_retries(self):
        def fail(*args):
            raise TransientError()
        result = self.run_job(self.enqueue(), source=fail)
        self.assertEqual(result["repairs"], {"source": 2})
        self.assertEqual(result["state"], "BLOCKED")
        count = 0

        def once(*args):
            nonlocal count
            count += 1
            if count == 1:
                raise TransientError()
            stage(*args)

        self.spec["limits"]["max_repairs_total"] = 1
        result = self.run_job(self.enqueue(), source=once, design=fail)
        self.assertEqual(result["repairs"], {"source": 1})
        self.assertEqual(result["state"], "BLOCKED")

    def test_failure_classification(self):
        for exc, expected in ((RuntimeError, "FAILED"), (ValueError, "BLOCKED"), (PermissionError, "BLOCKED")):
            def error(*args):
                raise exc("sensitive message")
            job = self.enqueue()
            result = self.run_job(job, source=error)
            self.assertEqual(result["state"], expected)
            self.assertEqual(result["repairs"], {})
            self.assertNotIn("sensitive", str(self.worker.events(job)))

    def test_cancel_and_duplicate_claim(self):
        job = self.enqueue()
        child = None

        def render(spec, inputs, output):
            nonlocal child
            with self.assertRaises(Busy):
                Runner(self.root).run(job, stages(), verify=verify)
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
            self.addCleanup(child.kill)
            timer = threading.Timer(0.05, self.worker.cancel, args=(job,))
            timer.start()
            wait_process(child)

        result = self.run_job(job, render=render)
        self.assertEqual(result["state"], "CANCELLED")
        self.assertIsNotNone(child.poll())
        self.assertEqual(set(result["outputs"]), {"source", "design"})
        self.assertEqual(self.run_job(job), result)

    def test_deadline_blocks_commit(self):
        self.spec["limits"]["max_runtime_seconds"] = 1

        def slow(*args):
            time.sleep(1.05)
            stage(*args)

        result = self.run_job(self.enqueue(), source=slow)
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(result["outputs"], {})

    def test_heartbeat_keeps_claim(self):
        self.worker = Runner(self.root, lease_seconds=3)
        job = self.enqueue()

        def slow(*args):
            with self.worker._read() as db:
                original = self.worker._row(db, job)
            # Cross a full lease in real time, allowing the heartbeat to run
            # even when several CPU-intensive suites share a CI machine.
            time.sleep(self.worker.lease + 0.5)
            with self.worker._read() as db:
                renewed = self.worker._row(db, job)
            self.assertEqual(renewed["lease"], original["lease"])
            self.assertGreater(renewed["expires"], original["expires"])
            self.assertGreater(renewed["expires"], time.time())
            with self.assertRaises(Busy):
                Runner(self.root).run(job, stages(), verify=verify)
            stage(*args)
        self.assertEqual(self.run_job(job, source=slow)["state"], "PACKAGED")

    def crash(self, moment):
        job = self.enqueue()
        env = {**os.environ, "PYTHONPATH": str(ROOT / "services/factory")}
        result = subprocess.run([sys.executable, __file__, str(self.root), job, moment], env=env, timeout=30)
        self.assertEqual(result.returncode, 42)
        self.assertEqual(self.worker.status(job)["state"], "RENDERING")
        # Verify the dead child's claim still fences competitors before
        # simulating expiry, as in the S14 process-death tests.
        with self.assertRaises(Busy):
            self.run_job(job)
        with self.worker._transaction() as db:
            expired = db.execute("UPDATE jobs SET expires=0 WHERE id=? AND lease IS NOT NULL", (job,))
            self.assertEqual(expired.rowcount, 1)
        return job

    def test_exit_after_rename(self):
        job = self.crash("after")
        result = Runner(self.root).run(job, {"evaluate": report}, verify=verify)
        self.assertEqual(result["state"], "PACKAGED")
        self.assertIn("recover", [e["detail"] for e in self.worker.events(job)])

    def test_exit_before_rename(self):
        result = self.run_job(self.crash("before"), render=None)
        self.assertEqual(result["state"], "PACKAGED")

    def test_tampered_orphan_blocked(self):
        job = self.crash("after")
        for item in (self.root / job / "attempts").glob("*/manifest.json"):
            if json.loads(item.read_bytes())["stage"] == "render":
                (item.parent / "artifacts" / "sample.txt").write_text("tampered")
        self.assertEqual(self.run_job(job, render=None)["state"], "BLOCKED")


if __name__ == "__main__":
    crash_worker(Path(sys.argv[1]), *sys.argv[2:])
