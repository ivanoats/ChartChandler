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
from chart_chandler.runner import Busy, STAGES, Runner, _Claim

APPROVAL = {"max_cost_usd": 0, "test_double": True}


class DatabaseLocks(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.spec = json.loads((ROOT / "examples/fictional-web.json").read_bytes())
        self.held, self.release = Event(), Event()
        self.pool = self.enterContext(ThreadPoolExecutor(1))
        self.addCleanup(self.release.set)

    def hold(self, seconds, begin):
        with closing(sqlite3.connect(self.root / "jobs.sqlite3", isolation_level=None)) as db:
            db.execute(begin)
            db.execute("SELECT 1 FROM jobs LIMIT 1").fetchone()
            self.held.set()
            self.release.wait(seconds)
            db.execute("ROLLBACK")

    def lock(self, seconds, begin="BEGIN IMMEDIATE"):
        holder = self.pool.submit(self.hold, seconds, begin)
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

    def test_reader_delays_initial_claim_commit(self):
        worker = Runner(self.root, lease_seconds=6)
        job = worker.enqueue(self.spec, APPROVAL)
        # A shared reader lets the claim calculate its expiry and write, but
        # holds COMMIT until less than a full heartbeat interval remains.
        self.lock(4.5, "BEGIN")
        result = self.work(worker, job, lambda: time.sleep(3))
        self.assertEqual(result["state"], "PACKAGED")
        self.assertEqual(result["repairs"], {})

    def test_reader_delays_renewal_commit(self):
        worker = Runner(self.root, lease_seconds=6)
        job = worker.enqueue(self.spec, APPROVAL)
        with worker._transaction() as db:
            db.execute("UPDATE jobs SET lease='owner', expires=1006 WHERE id=?", (job,))
        claim = _Claim(worker, job, "owner", 1006, 1100)
        reader = self.lock(10, "BEGIN")
        waits = []

        # Use real SQLite contention and advance the clock only at the two
        # waits. The renewal starts at 1002 but commits late at 1005.
        def wait(seconds):
            waits.append(seconds)
            if len(waits) == 1:
                clock.return_value += seconds
            elif len(waits) == 2:
                self.assertEqual(claim.expires, 1006)
                clock.return_value = 1005
                self.release.set()
                reader.result()
            else:
                return True
            return False

        with patch("chart_chandler.runner.time.time", return_value=1000) as clock, patch.object(claim.stop, "wait", wait):
            worker._pulse(claim)
        self.assertEqual(claim.expires, 1008)
        self.assertEqual(waits[0], 2)
        self.assertEqual(waits[2], 0)  # The next heartbeat is already due.

    def test_heartbeat_retries_and_keeps_the_lease(self):
        worker = Runner(self.root, lease_seconds=12)
        job = worker.enqueue(self.spec, APPROVAL)

        def during():
            # The first heartbeat (at 4s) encounters over 5s of contention.
            # Stay in the same callback past the original lease.
            self.lock(9.5).result()
            time.sleep(3)

        self.assertEqual(self.work(worker, job, during)["state"], "PACKAGED")

    def test_checkpoint_read_waits_out_an_exclusive_lock_once(self):
        worker = Runner(self.root)
        job = worker.enqueue(self.spec, APPROVAL)
        calls = []

        def during():
            calls.append("design")
            self.lock(5.5, "BEGIN EXCLUSIVE")

        result = self.work(worker, job, during)
        self.assertEqual(result["state"], "PACKAGED")
        self.assertEqual(result["repairs"], {})
        self.assertEqual(calls, ["design"])

    def test_exclusive_lock_cannot_extend_a_short_lease(self):
        worker = Runner(self.root, lease_seconds=.6)
        job = worker.enqueue(self.spec, APPROVAL)
        holders = []
        with self.assertRaises(Busy):
            self.work(worker, job, lambda: holders.append(self.lock(5, "BEGIN EXCLUSIVE")))
        self.assertFalse(holders[0].done())
        self.release.set()
        holders[0].result()
        self.assertEqual(worker.status(job)["state"], "DESIGNING")
        self.assertEqual(self.work(worker, job, lambda: None)["state"], "PACKAGED")

    def test_expired_commit_rolls_back_but_keeps_the_renamed_output(self):
        worker = Runner(self.root, lease_seconds=.6)
        job = worker.enqueue(self.spec, APPROVAL)
        original = worker._event
        holders, calls = [], []

        def block_commit(db, key, state, detail):
            if state == "DESIGNING" and detail == "checkpoint":
                # SQLITE_BUSY on COMMIT, after the rename and both SQL writes.
                holders.append(self.lock(5, "BEGIN"))
            original(db, key, state, detail)

        def during():
            calls.append("design")

        with patch.object(worker, "_event", block_commit), self.assertRaises(Busy):
            self.work(worker, job, during)
        self.assertFalse(holders[0].done())
        self.release.set()
        holders[0].result()
        self.assertEqual(list(worker.status(job)["outputs"]), ["source"])
        self.assertEqual(self.work(worker, job, during)["state"], "PACKAGED")
        self.assertEqual(calls, ["design"])
        details = [e["detail"] for e in worker.events(job) if e["state"] == "DESIGNING"]
        self.assertEqual(details, ["start", "recover", "checkpoint"])

    def test_delayed_commit_cannot_package_after_the_deadline(self):
        worker = Runner(self.root)
        self.spec["limits"]["max_runtime_seconds"] = 1
        job = worker.enqueue(self.spec, APPROVAL)
        original = worker._event

        def block_commit(db, key, state, detail):
            if state == "PACKAGED":
                self.lock(1.25, "BEGIN")
            original(db, key, state, detail)

        with patch.object(worker, "_event", block_commit):
            self.assertEqual(self.work(worker, job, lambda: None)["state"], "BLOCKED")
        self.assertNotIn("ACCEPTED", [e["state"] for e in worker.events(job)])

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
        done = worker.enqueue(self.spec, APPROVAL)
        self.work(worker, done, lambda: None)
        holder = self.lock(30)
        start = time.monotonic()
        reader = Runner(self.root)
        self.assertEqual(reader.status(job)["state"], "APPROVED")
        self.assertEqual(reader.version(job), "0.1")
        self.assertEqual(len(reader.recent()), 2)
        self.assertEqual(reader.artifact(done, "render", "render"), b"render")
        with reader._read() as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("UPDATE jobs SET state='FAILED'")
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
