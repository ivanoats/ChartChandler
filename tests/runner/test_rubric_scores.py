"""Exercise generated ratings on a real blocked print job, without an owner decision."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import cli, human_review, rubric_scores
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory


class SyntheticScoring(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(cls.enterClassContext(TemporaryDirectory()))
        factory = Factory(cls.source)
        spec = drafts(propose(json.loads((ROOT/"examples/intake/workshop.json").read_bytes())))[0]
        entry = factory.store.create(spec)
        approval = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · synthetic benchmark only")
        cls.job = factory.enqueue(approval["id"])
        cls.state = factory.work(cls.job)
        assert cls.state["state"] == "BLOCKED"

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.factory = Factory(shutil.copytree(self.source, self.root / "runs"))
        self.enterContext(patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.root)))

    def invoke(self, *args):
        output = StringIO()
        with redirect_stdout(output), patch("sys.argv", ["chart-chandler", *args]):
            self.assertEqual(cli.main(), 0)
        return json.loads(output.getvalue())

    def blank(self, reviewer="a"):
        return self.invoke("rubric-template", self.job, "--reviewer-id", reviewer, "--round", "1")

    def test_blind_submission_and_opt_in_review_output(self):
        before = self.invoke("review-status", self.job)
        self.assertEqual(self.invoke("rubric-report", self.job)["unscored"], [self.job])
        second = self.blank("b")
        first = self.blank()
        pdf = self.factory.jobs.artifact(self.job, "render", "atlas.pdf")
        self.assertEqual(first["artifact_sha256"], sha256(pdf).hexdigest())
        self.assertEqual(first["candidate_sha256"], before["binding"]["candidate_sha256"])
        path = self.root / "control.json"
        first["scores"] = dict.fromkeys(first["scores"], 2)
        save(path, first)
        receipt = self.invoke("rubric-record", self.job, str(path), "--synthetic")
        self.assertEqual(receipt["score_sha256"], digest(first))
        self.assertEqual(self.blank("b"), second)
        self.assertEqual(self.invoke("review-status", self.job), before)
        review = self.invoke("review-status", self.job, "--rubric")
        one = review.pop("synthetic_rubric")
        self.assertEqual(review, before)
        self.assertEqual(one["agreement"]["artifacts"][0]["status"], "reliability unmeasured")
        second["scores"] = dict(first["scores"], visual_hierarchy=0)
        save(path, second)
        self.invoke("rubric-record", self.job, str(path), "--synthetic")
        paired = self.invoke("rubric-report", self.job, "--seed", "7")
        self.assertEqual(paired["records"], [first, second])
        self.assertEqual(paired["agreement"]["pairs"][0]["dimensions"]["visual_hierarchy"]
                         ["mean_absolute_gap"]["estimate"], 2)
        self.assertEqual(paired["agreement"]["artifacts"][0]["status"], "unresolved")
        self.assertEqual(self.invoke("review-status", self.job), before)
        self.assertEqual(self.factory.jobs.status(self.job), self.state)

    def test_no_replacement_even_across_concurrent_writers(self):
        first = dict(self.blank(), scores={"visual_hierarchy": 1})
        other = dict(first, scores={"visual_hierarchy": 0})

        def submit(row):
            try:
                return rubric_scores.record(self.factory, self.job, row)
            except ValueError as error:
                self.assertIn("Conflicting score", str(error))

        with ThreadPoolExecutor(2) as pool:
            receipts = list(pool.map(submit, [first, other]))
        self.assertEqual(receipts.count(None), 1)
        winner = [first, other][1 - receipts.index(None)]
        self.assertIn(submit(winner), receipts)
        later = dict(winner, round=2)
        self.assertIsNotNone(submit(later))
        saved = rubric_scores.report(Factory(self.root/"runs"), [self.job])
        self.assertEqual(saved["records"], [winner, later])
        self.assertEqual(saved["agreement"]["pairs"], [])

    def test_refuse_stale_or_tampered_scores(self):
        row = dict(self.blank(), scores={"visual_hierarchy": 1})
        for key in ("candidate_sha256", "artifact_sha256", "rubric_version"):
            with self.assertRaises(ValueError):
                rubric_scores.record(self.factory, self.job, dict(row, **{key: "f"*64}))
        for key in ("terrain_contrast", "edge_matching"):
            with self.assertRaisesRegex(ValueError, "require"):
                rubric_scores.record(self.factory, self.job, dict(row, not_applicable={key: "absent"}))
        rubric_scores.record(self.factory, self.job, row)
        with self.factory.jobs._transaction() as db:
            db.execute("UPDATE synthetic_rubric_scores SET reviewer='x'")
        with self.assertRaisesRegex(ValueError, "Stored score"):
            rubric_scores.report(self.factory, [self.job])
        self.assertEqual(human_review.status(self.factory, self.job)["state"], "AWAITING_REVIEW")

    def test_changed_output_blocks_read_and_write(self):
        row = dict(self.blank(), scores={"visual_hierarchy": 1})
        rubric_scores.record(self.factory, self.job, row)
        (self.root / "runs" / self.state["outputs"]["render"] / "atlas.pdf").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            rubric_scores.report(self.factory, [self.job])
        with self.assertRaises(ValueError):
            rubric_scores.record(self.factory, self.job, dict(row, round=2))
