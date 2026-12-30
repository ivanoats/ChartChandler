"""S14 local fault injection using S9's test doubles and real temporary files."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from chart_chandler.contracts import ROOT
from chart_chandler.runner.review import Attempt, ReviewJournal
from tests.test_s9_contracts import bind, example


# Crash inside a separate interpreter with no orderly close or rollback. Inject
# faults only in the test SQLite connection, leaving the production code intact.
_CHILD = """
import json, os, sqlite3, sys
from pathlib import Path
from chart_chandler.approval import Approvals
from chart_chandler.runner.review import ReviewJournal
from chart_chandler.s9 import Evidence
from chart_chandler.store import DraftStore

path, stage, side = sys.argv[1:]
base = Path(path).parent
spec, approval, docs, pins = json.load(sys.stdin)
journal = ReviewJournal(Path(path))
authority = Approvals(DraftStore(base/'drafts.db'))
connect = sqlite3.connect
class Crash(sqlite3.Connection):
    def commit(self):
        current = self.execute('SELECT stage FROM review_history ORDER BY ordinal DESC LIMIT 1').fetchone()
        if current == (stage,):
            if side == 'after':
                super().commit()
            os._exit(42)
        super().commit()

def hook(target, *args, **kwargs):
    if str(target) == path:
        kwargs['factory'] = Crash
    return connect(target, *args, **kwargs)

sqlite3.connect = hook
journal.replay(spec, approval, docs, authority=authority, evidence=Evidence(**pins),
               artifacts=base/'artifacts', references=base/'references')
"""


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.spec, self.approval, self.docs, self.options = example(self.root, "print")
        self.path = self.root/"replay.sqlite3"

    def replay(self, path=None, **overrides):
        return ReviewJournal(path or self.path).replay(
            self.spec, self.approval, self.docs, **(self.options | overrides))

    def history(self, path=None):
        with closing(sqlite3.connect(path or self.path)) as db:
            return db.execute("SELECT * FROM review_history ORDER BY ordinal").fetchall()

    def interrupt(self, path, stage, side):
        result = subprocess.run(
            [sys.executable, "-B", "-c", _CHILD, str(path), stage, side],
            cwd=ROOT, text=True, capture_output=True, timeout=30,
            input=json.dumps([self.spec, self.approval, self.docs, asdict(self.options["evidence"])]))
        self.assertEqual(result.returncode, 42, result.stderr)

    def test_kill_before_and_after_every_commit(self):
        clean = self.replay()
        self.assertIs(clean["accepted"], False)
        history = self.history()
        self.assertEqual([row[3] for row in history], ["selection", "render", "qa", "review"])
        for i, stage in enumerate(("selection", "render", "qa", "review")):
            for side in ("before", "after"):
                with self.subTest(stage=stage, side=side):
                    path = self.root/f"{stage}-{side}.db"
                    self.interrupt(path, stage, side)
                    self.assertEqual(self.history(path), history[:i + int(side == "after")])
                    self.assertEqual(self.replay(path), clean)
                    self.assertEqual(self.history(path), history)

    def test_contended_claim_and_replay_are_idempotent(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.replay(), range(2)))
        self.assertEqual(results, [self.replay()] * 2)
        self.assertEqual(len(self.history()), 4)
        self.assertIs(results[0]["accepted"], False)

    def test_cancellation_survives_restart_and_preserves_evidence(self):
        self.interrupt(self.path, "qa", "before")
        saved = self.history()
        self.assertEqual(len(saved), 2)
        ReviewJournal(self.path).cancel("trial")
        with self.assertRaisesRegex(ValueError, "cancelled"):
            self.replay()
        self.assertEqual(self.history(), saved)

    def test_interrupted_selection_freezes_the_full_binding(self):
        self.interrupt(self.path, "selection", "after")
        self.docs["review-decision"]["reasons"] = ["Replacement"]
        with self.assertRaisesRegex(ValueError, "history"):
            self.replay(evidence=bind(self.docs, self.approval))
        self.assertEqual(len(self.history()), 1)

    def test_full_replay_still_requires_original_authority_and_files(self):
        self.replay()
        saved = self.history()
        for field in ("candidate_hash", "qa_hash", "review_hash", "registry_hash", "run_hash"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.replay(evidence=replace(self.options["evidence"], **{field: "1"*64}))
        with patch.object(self.options["authority"], "verify", return_value=False), self.assertRaises(ValueError):
            self.replay()
        (self.root/"artifacts"/"map.pdf").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Payload changed"):
            self.replay()
        self.assertEqual(self.history(), saved)

    def test_missing_or_edited_checkpoint_is_not_silently_rebuilt(self):
        for action in ("DELETE FROM review_history WHERE stage='review'",
                       "UPDATE review_history SET payload=x'00' WHERE stage='qa'"):
            path = self.root/(action.split()[0]+".db")
            self.replay(path)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute(action)
            with self.assertRaisesRegex(ValueError, "history"):
                self.replay(path)

    def test_rehashed_unverified_or_costly_records_never_enter_history(self):
        original = deepcopy(self.docs)
        for mutation in ("unverified", "model", "cost_usd", "missing", "waive", "duplicate"):
            self.docs = deepcopy(original)
            checks = self.docs["qa-report"]["checks"]
            if mutation == "unverified":
                checks[0]["verdict"] = mutation
            elif mutation == "waive":
                checks[0]["severity"] = "advisory"
            elif mutation == "missing":
                checks.pop()
            elif mutation == "duplicate":
                checks.append(checks[0])
            else:
                self.docs["run-manifest"][mutation] = 1 if mutation == "cost_usd" else "external"
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.replay(evidence=bind(self.docs, self.approval))
            self.assertFalse(self.history())

    def prepare(self, decision, number):
        if number:
            self.docs = deepcopy(self.docs)
            old = self.options["artifacts"]
            folder = self.root/f"repair-{number}"
            shutil.copytree(old, folder)
            self.options["artifacts"] = folder
            row = self.docs["candidate-manifest"]["artifacts"][0]
            raw = f"Simulated new bytes {number}".encode()
            (folder/row["path"]).write_bytes(raw)
            row["sha256"] = sha256(raw).hexdigest()
            attempt = self.docs["run-manifest"]["attempts"][0]
            attempt["attempt_id"] = self.docs["candidate-manifest"]["attempt_id"] = f"new-{number}"
            for key, kind in [("candidate_id", "candidate-manifest"), ("qa_id", "qa-report"),
                              ("review_id", "review-decision")]:
                attempt[key] = self.docs[kind]["id"] = f"{kind}-{number}"
            self.docs["run-manifest"]["started_at"] = self.docs["run-manifest"]["ended_at"]
        self.docs["review-decision"]["decision"] = decision
        self.docs["run-manifest"]["status"] = "reviewed" if decision == "approve" else "blocked"
        self.options["evidence"] = bind(self.docs, self.approval)
        return Attempt(self.docs, self.options["evidence"], self.options["artifacts"])

    def test_repair_requires_recorded_request_and_fresh_evidence(self):
        self.docs["qa-report"]["checks"][0]["verdict"] = "fail"
        previous = self.prepare("repair", 0)
        self.assertEqual(self.replay()["decision"], "repair")
        self.prepare("approve", 1)
        self.docs["qa-report"]["checks"][0]["verdict"] = "pass"
        self.options["evidence"] = bind(self.docs, self.approval)
        with self.assertRaisesRegex(ValueError, "history"):
            self.replay(previous=(previous,), path=self.root/"empty.db")
        with self.assertRaisesRegex(ValueError, "history"):
            self.replay()
        with self.assertRaises(ValueError):
            self.replay(previous=(previous,), evidence=previous.evidence)
        repaired = self.replay(previous=(previous,))
        self.assertEqual((repaired["decision"], repaired["accepted"]), ("approve", False))
        self.assertEqual(len(self.history()), 8)
        with self.assertRaisesRegex(ValueError, "history"):
            self.replay_original(previous)
        (previous.artifacts/"map.pdf").write_bytes(b"stale")
        with self.assertRaisesRegex(ValueError, "Payload changed"):
            self.replay(previous=(previous,))

    def replay_original(self, attempt):
        return ReviewJournal(self.path).replay(
            self.spec, self.approval, attempt.documents, authority=self.options["authority"],
            references=self.options["references"], evidence=attempt.evidence, artifacts=attempt.artifacts)

    def test_rejection_is_terminal(self):
        previous = self.prepare("reject", 0)
        self.assertEqual(self.replay()["decision"], "reject")
        self.prepare("approve", 1)
        with self.assertRaisesRegex(ValueError, "Invalid repair"):
            self.replay(previous=(previous,))

    def test_elapsed_time_counts_across_repairs(self):
        prior = self.prepare("repair", 0)
        self.replay()
        self.prepare("approve", 1)
        run = self.docs["run-manifest"]
        # The second attempt alone spans exactly the approved 1,200 seconds.
        run["ended_at"] = run["created_at"] = "2026-01-01T00:20:01Z"
        self.options["evidence"] = bind(self.docs, self.approval)
        with self.assertRaisesRegex(ValueError, "Original run budget"):
            self.replay(previous=(prior,))

    def test_no_live_ledger_or_links(self):
        with self.assertRaisesRegex(ValueError, "isolated"):
            ReviewJournal(self.root/"drafts.db")
        link = self.root/"link.db"
        link.symlink_to(self.path)
        with self.assertRaisesRegex(ValueError, "Linked"):
            ReviewJournal(link)
        with self.assertRaisesRegex(ValueError, "Trusted evidence"):
            self.replay(evidence=None)
        self.assertFalse(self.history())

    def test_immutable_identity_and_bounded_repairs(self):
        previous = []
        for n in range(3):
            current = self.prepare("repair", n)
            self.assertEqual(self.replay(previous=tuple(previous))["attempts"], n+1)
            if n == 1:
                with self.assertRaisesRegex(ValueError, "Reused"):
                    self.replay(previous=(*previous, current))
            previous.append(current)
        self.prepare("approve", 3)
        with self.assertRaisesRegex(ValueError, "limit"):
            self.replay(previous=tuple(previous))
        self.assertEqual(len(self.history()), 12)
