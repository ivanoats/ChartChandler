"""The guide evaluator must read every checkpoint through its immutable ledger."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.evaluate.guide_pair import _Ledger
from chart_chandler.runner import Blocked


class GuideLedgerTests(TestCase):
    def test_read_snapshot_without_opening_another_database(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        path = directory/"jobs.sqlite3"
        job, attempt = "a"*32, "b"*64
        folder = directory/job/"attempts"/attempt
        (folder/"artifacts").mkdir(parents=True)
        payload = b'{"synthetic":true}'
        artifact = folder/"artifacts"/"guide.json"
        artifact.write_bytes(payload)
        manifest = json.dumps({"files": {"guide.json": sha256(payload).hexdigest()}}).encode()
        (folder/"manifest.json").write_bytes(manifest)
        done = json.dumps({"render": {"key": attempt, "manifest": sha256(manifest).hexdigest()}})
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE jobs (id TEXT, state TEXT, done TEXT, repairs TEXT)")
            db.execute("CREATE TABLE events (id INTEGER, job TEXT, state TEXT)")
            db.execute("INSERT INTO jobs VALUES (?, 'BLOCKED', ?, '{}')", (job, done))
            db.execute("INSERT INTO events VALUES (1, ?, 'BLOCKED')", (job,))
            db.commit()

        before = path.read_bytes()
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            db.row_factory = sqlite3.Row
            with patch("sqlite3.connect", side_effect=AssertionError("unexpected second connection")):
                ledger = _Ledger(directory, db)
                self.assertEqual(ledger.status(job)["state"], "BLOCKED")
                self.assertEqual(ledger.events(job), [{"id": 1, "job": job, "state": "BLOCKED"}])
                self.assertEqual(ledger.artifact(job, "render", "guide.json"), payload)
                artifact.write_bytes(b"changed")
                with self.assertRaisesRegex(Blocked, "artifact changed"):
                    ledger.artifact(job, "render", "guide.json")
        self.assertEqual(path.read_bytes(), before)
