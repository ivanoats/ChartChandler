"""Read-only revalidation for a planned review stop."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.runner import PENDING_STAGES
from chart_chandler.runner.review_inputs import _trace, verified
from chart_chandler.workflow import Factory


class RecoveryTrace(unittest.TestCase):
    def setUp(self):
        self.factory = Factory(Path(self.enterContext(TemporaryDirectory())))
        self.db = self.enterContext(self.factory.jobs._transaction())
        self.limits = dict(max_repairs_per_stage=2, max_repairs_total=5)

    def trace(self, *details, **charges):
        for state, detail in [
            ("APPROVED", "queued"), ("SOURCING", "start"),
            *(("SOURCING", detail) for detail in details),
            ("SOURCING", "checkpoint"), ("BLOCKED", "independent checks incomplete or failed"),
        ]:
            self.factory.jobs._event(self.db, "trial", state, detail)
        return _trace(self.db, "trial", ["source"], self.limits, charges)[0]

    def test_retry_is_not_proof_of_interruption(self):
        self.assertIsNone(self.trace("retry", source=1))

    def test_resume_inside_callback_is_not_a_between_stage_handoff(self):
        with self.assertRaisesRegex(ValueError, "resume"):
            self.trace("resume")

    def test_recover_can_repeat_after_a_second_interruption(self):
        self.assertTrue(self.trace("recover", "recover"))

    def test_unaccounted_retry(self):
        with self.assertRaises(ValueError):
            self.trace("retry")

    def test_recovery_requires_durable_intent_until_checkpoint(self):
        with self.assertRaises(ValueError):
            self.trace("recover", "retry", source=1)

    def test_only_internal_job_ids(self):
        for value in ("../trial", "/", ".","f"*31, None):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "job id"):
                verified(self.factory, value, self.db)


@unittest.skipUnless(os.getenv("CHART_CHANDLER_NATIVE"), "Needs local atlas fonts")
class PlannedReviewInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.factory = Factory(root)
        spec = drafts(propose(json.loads((ROOT/"examples/intake/workshop.json").read_bytes())))[0]
        entry = cls.factory.store.create(spec)
        approval = cls.factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · synthetic benchmark only")
        cls.job = cls.factory.enqueue(approval["id"])
        rename = Path.rename

        def interrupt(path, target):
            renamed = rename(path, target)
            if (renamed / "artifacts" / "run.json").is_file():
                raise Interrupted
            return renamed

        class Interrupted(BaseException):
            pass

        with patch.object(Path, "rename", interrupt):
            try:
                cls.factory.work(cls.job)
            except Interrupted:
                pass
        with cls.factory.jobs._transaction() as db:
            db.execute("UPDATE jobs SET expires=0 WHERE id=?", (cls.job,))
        cls.status = cls.factory.work(cls.job)

    def test_recovered_final_attempt_only(self):
        events = self.factory.jobs.events(self.job)
        with self.factory.jobs._transaction() as db:
            snapshot = verified(self.factory, self.job, db)
            self.assertEqual(db.total_changes, 0)
        self.assertTrue(snapshot["recovery"])
        self.assertEqual(snapshot["events_sha256"], digest(events))
        self.assertEqual(list(snapshot["inputs"]), list(PENDING_STAGES))
        binding = snapshot["binding"]
        self.assertEqual(binding["attempt_id"], Path(self.status["outputs"]["render"]).parent.name)
        self.assertNotEqual(binding["attempt_id"], Path(self.status["outputs"]["render-0"]).parent.name)
        self.assertEqual(binding["candidate_sha256"], digest(snapshot["candidate"]))
        self.assertEqual(binding["qa_sha256"], digest(snapshot["qa"]))
        art = snapshot["inputs"]["render"]
        self.assertIn("run.json", binding["artifacts"])
        self.assertEqual(binding["artifacts"], {p.relative_to(art).as_posix(): sha256(p.read_bytes()).hexdigest()
                                                for p in art.rglob("*") if p.is_file()})

    def test_rejects_substitution_even_with_unchanged_final_artifacts(self):
        with self.factory.jobs._transaction() as db:
            saved = json.loads(db.execute("SELECT done FROM jobs").fetchone()[0])
            for change in ("decision", "key", "order"):
                done = deepcopy(saved)
                if change == "decision":
                    done["evaluate-0"]["decision"]["overrides"]["placement"] = "leaders"
                elif change == "key":
                    done["render"] = done["render-0"]
                else:
                    done["selection"] = done.pop("selection")
                db.execute("UPDATE jobs SET done=?", (json.dumps(done),))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    verified(self.factory, self.job, db)
            db.rollback()

    def test_review_requires_the_expected_stop(self):
        with self.factory.jobs._transaction() as db:
            db.execute("UPDATE events SET detail='Blocked' WHERE state='BLOCKED'")
            with self.assertRaises(ValueError):
                verified(self.factory, self.job, db)
            db.rollback()

    def test_revalidates_prior_and_current_qa(self):
        with self.factory.jobs._transaction() as db:
            for name in ("evidence-0", "evidence"):
                path = self.factory.jobs.runs / self.status["outputs"][name] / "qa-report.json"
                original = path.read_bytes()
                try:
                    path.write_bytes(original + b" ")
                    with self.subTest(name=name), self.assertRaisesRegex(ValueError, "artifact mismatch"):
                        verified(self.factory, self.job, db)
                finally:
                    path.write_bytes(original)

    def test_rechecks_live_authority(self):
        with self.factory.jobs._transaction() as db, patch.object(self.factory.authority, "verify", return_value=False):
            with self.assertRaisesRegex(ValueError, "approval"):
                verified(self.factory, self.job, db)
