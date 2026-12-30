import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.runner import PLANNED_VERSION
from chart_chandler.workflow import Factory


class PlannedWorkflow(TestCase):
    def setUp(self):
        self.factory = Factory(Path(self.enterContext(TemporaryDirectory())))
        self.proposal = propose(json.loads((ROOT/"examples/intake/workshop.json").read_bytes()))
        self.paper, self.web = drafts(self.proposal)

    def approve_fixture(self, spec):
        entry = self.factory.store.create(spec)
        return self.factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · synthetic benchmark only")

    def test_each_medium_needs_its_own_approval_and_worker(self):
        record = self.approve_fixture(self.paper)
        self.assertFalse(self.factory.authority.verify(self.web,record))
        with self.assertRaises(ValueError):
            self.factory.enqueue(record["id"], pending=True)
        job = self.factory.enqueue(record["id"])
        self.assertEqual(self.factory.jobs.version(job), PLANNED_VERSION)
        for wrong in ("factory-0.3.1", "factory-0.3.1-pending"):
            other = self.factory.jobs.enqueue(self.paper,record,version=wrong)
            status = self.factory.work(other)
            self.assertEqual(status["state"],"BLOCKED")
            self.assertFalse(status["outputs"])

    @skipUnless(os.getenv("CHART_BROWSER_TESTS") or os.getenv("CHART_CHANDLER_NATIVE"),
                "Set CHART_BROWSER_TESTS=1 with Chromium installed")
    def test_delivery_and_qa_follow_the_approved_proposal_on_each_attempt(self):
        for spec in (self.paper,self.web):
            approval = self.approve_fixture(spec)
            job = self.factory.enqueue(approval["id"])
            status = self.factory.work(job)
            def read(stage, name):
                return json.loads(self.factory.jobs.artifact(job,stage,name+".json"))
            with self.subTest(medium=spec["medium"]):
                self.assertEqual(status["state"],"BLOCKED")
                self.assertEqual(status["repairs"],{"render":1})
                self.assertEqual(read("selection","style-profile")["typography"]["size"],14)
                self.assertEqual(read("selection","design-plan")["scale"],30000)
                design = read("design","atlas")
                self.assertEqual(design["proposal"]["proposal_sha256"],digest(self.proposal))
                candidates = set()
                for suffix, placement in [("-0","preferred"), ("","alternates")]:
                    self.assertEqual(read("render"+suffix,"atlas"),design)
                    run = read("render"+suffix,"run")
                    self.assertEqual(run["approval_sha256"],digest(approval))
                    self.assertEqual(run["versions"]["placement"],placement)
                    candidate = read("candidate"+suffix,"candidate-manifest")
                    candidates.add(candidate["id"])
                    report = read("evidence"+suffix,"qa-report")
                    self.assertEqual(report["candidate_hash"],digest(candidate))
                    verdicts = {c["id"]:c["verdict"] for c in report["checks"]}
                    expected = {k:"pass" for k in spec["acceptance_checks"]}
                    expected.update({"VIS-01":"unverified","RUN-01":"unverified"})
                    if suffix:
                        expected["LBL-01"]="fail"
                    self.assertEqual(verdicts,expected)
                self.assertEqual(len(candidates),2)
