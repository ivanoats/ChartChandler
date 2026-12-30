"""Independent v0.3 checks. Use copies for fault injection and synthetic identities only."""
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chart_chandler.evaluate.benchmark import _events, _ledger
from chart_chandler.evaluate.review import _binding, assess, template


VERSION = "factory-0.3.1-pending"
TRACE = [("APPROVED", "queued")] + [
    (state, step) for state in ("SOURCING", "DESIGNING", "SELECTING", "RENDERING",
                                "RECORDING", "EVALUATING", "REVIEW_PENDING")
    for step in ("start", "checkpoint")
] + [("BLOCKED", "independent checks incomplete or failed")]


class ActiveTests(unittest.TestCase):
    def test_pending_trace_requires_every_stage_and_exact_recovery(self):
        _events(TRACE, False, VERSION)
        position = TRACE.index(("RENDERING", "checkpoint"))
        recovered = TRACE[:position] + [("RENDERING", "recover")] + TRACE[position:]
        _events(recovered, True, VERSION)
        for i in range(len(recovered)):
            with self.subTest(i=i), self.assertRaises(ValueError):
                _events(recovered[:i] + recovered[i+1:], True, VERSION)
        with self.assertRaises(ValueError):
            _events(TRACE, False)
        with self.assertRaises(ValueError):
            _events(recovered, False, VERSION)

    def test_perfect_legacy_ratings_cannot_approve_pending_jobs(self):
        jobs = [dict(id=str(i), pending={"qa_sha256": str(i)*64}) for i in range(4)]
        report = dict(version="0.1", accepted=False, checks=[
            dict(id=k, severity="blocking", verdict="unverified" if k == "VIS-01" else "pass")
            for k in ("RUN-01", "GEO-02", "GEO-03", "VIS-01")])
        latest = datetime(2000, 1, 1, tzinfo=timezone.utc)
        with patch("chart_chandler.evaluate.review._binding", return_value=(jobs, latest)), \
                patch("chart_chandler.evaluate.review.compare_benchmarks", return_value=report):
            form = template(None, None)
            self.assertEqual(assess(None, None, form), report)
            signed = deepcopy(form)
            signed.update(reviewer="Simulated", owner_decision="approve", reviewed_at="2001-01-01T00:00:00Z")
            signed["evidence"] = {k: "Simulated" for k in form["evidence"]}
            for row in signed["dimensions"].values():
                row.update(score=2, notes="Simulated")
            result = assess(None, None, signed)
            self.assertFalse(result["accepted"])
            self.assertIn("diagnostic only", result["checks"][-1]["observation"])


@unittest.skipUnless(os.getenv("CHART_PENDING_PRINT_RUNS") and os.getenv("CHART_PENDING_WEB_RUNS"),
                     "Set CHART_PENDING_PRINT_RUNS and CHART_PENDING_WEB_RUNS for v0.3 checkpoints")
class ActiveLedgerTests(unittest.TestCase):
    def setUp(self):
        self.printed = Path(os.environ["CHART_PENDING_PRINT_RUNS"])
        temp = Path(self.enterContext(TemporaryDirectory()))
        self.web = shutil.copytree(os.environ["CHART_PENDING_WEB_RUNS"], temp/"web")
        self.rows = _ledger(self.web)[0]
        self.job = self.rows[0]["id"]

    def test_pending_form_binds_all_evidence_and_rejects_rehashed_observations(self):
        jobs, _ = _binding(self.printed, self.web)
        self.assertEqual(len(jobs), 4)
        for j in jobs:
            self.assertEqual(set(j["pending"]), {"selection_manifest_sha256", "candidate_sha256",
                                                 "qa_sha256", "evaluation_sha256"})
        self.assertEqual(len({j["pending"]["qa_sha256"] for j in jobs}), 4)
        # Even rehashing the file and its matching durable checkpoint cannot
        # convert an observation into one absent from independent evaluation.
        done = json.loads(self.rows[0]["done"])
        folder = self.web/self.job/"attempts"/done["evidence"]["key"]
        path = folder/"artifacts"/"qa-report.json"
        qa = json.loads(path.read_bytes())
        qa["checks"][0]["observed"] = "Unmeasured observation"
        path.write_text(json.dumps(qa))
        index = folder/"manifest.json"
        manifest = json.loads(index.read_bytes())
        manifest["files"][path.name] = sha256(path.read_bytes()).hexdigest()
        index.write_text(json.dumps(manifest))
        done["evidence"]["manifest"] = sha256(index.read_bytes()).hexdigest()
        with closing(sqlite3.connect(self.web/"jobs.sqlite3")) as db, db:
            db.execute("UPDATE jobs SET done=? WHERE id=?", (json.dumps(done), self.job))
        with self.assertRaisesRegex(ValueError, "Pending observations"):
            _binding(self.printed, self.web)

    def test_missing_authority_and_mixed_pair_fail(self):
        with closing(sqlite3.connect(self.web/"drafts.sqlite3")) as db, db:
            db.execute("DELETE FROM approvals")
        with self.assertRaisesRegex(ValueError, "draft or approval"):
            _binding(self.printed, self.web)
        with closing(sqlite3.connect(self.web/"jobs.sqlite3")) as db, db:
            db.execute("UPDATE jobs SET version='factory-0.3.1' WHERE id=?", (self.job,))
        with self.assertRaisesRegex(ValueError, "Mixed"):
            _ledger(self.web)
