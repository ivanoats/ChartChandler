"""A busy job database must delay a worker, never fail its job."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
import time
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import ROOT
from chart_chandler.runner import Busy, STAGES, Runner

APPROVAL = {"max_cost_usd": 0, "test_double": True}


class DatabaseLocks(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.spec = json.loads((ROOT / "examples/fictional-web.json").read_bytes())
        self.held, self.release = Event(), Event()
        self.pool = self.enterContext(ThreadPoolExecutor(1))
        self.addCleanup(self.release.set)

    def hold(self, seconds):
        with closing(sqlite3.connect(self.root / "jobs.sqlite3", isolation_level=None)) as db:
            db.execute("BEGIN IMMEDIATE")
            self.held.set()
            self.release.wait(seconds)
            db.execute("ROLLBACK")

    def lock(self, seconds):
        holder = self.pool.submit(self.hold, seconds)
        self.assertTrue(self.held.wait(5))
        return holder

    def work(self, worker, job, during):
        def adapter(stage):
            def run(spec, inputs, output):
                if stage == "design":
                    during()
                if stage == "evaluate":
                    return dict(version="0.1", accepted=True, checks=[
                        dict(id=key, severity="blocking", verdict="pass", observation="mock", expected="mock",
                             evidence="mock", tolerance="exact") for key in spec["acceptance_checks"]])
                (output / stage).write_text(stage)
            return run

        return worker.run(job, {stage: adapter(stage) for stage in STAGES}, verify=lambda *_: True)

    def test_checkpoint_outlasts_a_long_write(self):
        worker = Runner(self.root)
        job = worker.enqueue(self.spec, APPROVAL)
        # Longer than SQLite's default five second wait, well inside the lease.
        result = self.work(worker, job, lambda: self.lock(6))
        self.assertEqual(result["state"], "PACKAGED")
        self.assertEqual(result["repairs"], {})

    def test_heartbeat_retries_and_keeps_the_lease(self):
        worker = Runner(self.root, lease_seconds=3)
        job = worker.enqueue(self.spec, APPROVAL)

        def during():
            # The first beat is due after one second and gives up after another.
            self.lock(2.3).result()
            time.sleep(1.7)

        self.assertEqual(self.work(worker, job, during)["state"], "PACKAGED")

    def test_exhausted_wait_leaves_the_job_resumable(self):
        worker = Runner(self.root)
        job = worker.enqueue(self.spec, APPROVAL)
        error = sqlite3.OperationalError("database is locked")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        with self.assertRaises(Busy), patch.object(worker, "_produce", side_effect=error):
            self.work(worker, job, lambda: None)
        self.assertEqual(worker.status(job)["state"], "SOURCING")
        with worker._transaction() as db:
            db.execute("UPDATE jobs SET expires=0 WHERE id=?", (job,))
        self.assertEqual(self.work(worker, job, lambda: None)["state"], "PACKAGED")

    def test_other_database_errors_still_fail_the_job(self):
        worker = Runner(self.root)
        job = worker.enqueue(self.spec, APPROVAL)
        error = sqlite3.OperationalError("disk I/O error")
        error.sqlite_errorcode = sqlite3.SQLITE_IOERR
        with patch.object(worker, "_produce", side_effect=error):
            self.assertEqual(self.work(worker, job, lambda: None)["state"], "FAILED")

    def test_reads_do_not_wait_for_a_writer(self):
        worker = Runner(self.root)
        job = worker.enqueue(self.spec, APPROVAL)
        holder = self.lock(30)
        start = time.monotonic()
        reader = Runner(self.root)
        self.assertEqual(reader.status(job)["state"], "APPROVED")
        self.assertEqual(reader.version(job), "0.1")
        self.assertEqual(len(reader.recent()), 1)
        self.assertEqual(len(reader.events(job)), 1)
        with reader.snapshot() as db:
            self.assertEqual(reader._row(db, job)["state"], "APPROVED")
        self.assertLess(time.monotonic() - start, 2)
        self.assertFalse(holder.done())

    def test_snapshot_holds_no_lock_and_does_not_change(self):
        worker = Runner(self.root)
        job = worker.enqueue(self.spec, APPROVAL)
        with worker.snapshot() as db:
            worker.cancel(job)
            self.assertEqual(worker._row(db, job)["state"], "APPROVED")
        self.assertEqual(worker.status(job)["state"], "CANCELLED")
