"""The single public source never enters the synthetic approval or packaging flow."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from chart_chandler import salish
from chart_chandler.contracts import digest_bytes, save
from chart_chandler.runner import Blocked
from chart_chandler.runner.policies import SALISH_VERSION
from chart_chandler.workflow import Factory


class ProofBoundary(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.factory = Factory(self.root / "jobs")
        self.spec = salish.draft("print")
        self.request = salish.permit(self.spec)

    def test_closed_registration_and_cost(self):
        enqueue = self.factory.jobs.enqueue
        for version in ("0.1", "custom", "factory-0.3.1-planned"):
            with self.assertRaises(Blocked):
                enqueue(self.spec, self.request, version=version)
        for changed in (dict(self.spec, synthetic=True), dict(self.spec, layers=[]),
                        dict(self.spec, limits=dict(self.spec["limits"], max_cost_usd=1)),
                        dict(self.spec, status="approved"), dict(self.spec, acceptance_checks=[]),
                        dict(self.spec, sources=[dict(self.spec["sources"][0], license="other")])):
            with self.assertRaises(Blocked):
                enqueue(changed, salish.permit(changed), version=SALISH_VERSION)
        with self.assertRaises(Blocked):
            enqueue(self.spec, dict(self.request, scope="publish"), version=SALISH_VERSION)
        with patch.object(salish.workspace, "INSTALLED", True), self.assertRaisesRegex(ValueError, "checkout"):
            enqueue(self.spec, self.request, version=SALISH_VERSION)
        self.assertEqual(self.factory.jobs.recent(), [])

    def test_reverify_on_claim_and_refuse_substitute_callbacks(self):
        jobs = self.factory.jobs
        job = jobs.enqueue(self.spec, self.request, version=SALISH_VERSION)
        self.assertEqual(jobs.status(job)["state"], "QUEUED")
        with self.assertRaises(Blocked):
            jobs.run(job, {}, version=SALISH_VERSION, verify=lambda *_: True)
        with self.assertRaises(ValueError):
            self.factory.work(job, team=object())
        with patch.object(salish.data, "load", side_effect=ValueError("source drift")):
            stopped = self.factory.work(job)
        self.assertEqual(stopped["state"], "BLOCKED")
        self.assertEqual(stopped["outputs"], {})

    def test_failed_evaluation_cannot_request_review(self):
        jobs = self.factory.jobs
        job = jobs.enqueue(self.spec, self.request, version=SALISH_VERSION)
        with patch("chart_chandler.evaluate.salish.automated_pass", return_value=False):
            self.assertEqual(self.factory.work(job)["state"], "BLOCKED")
        self.assertEqual(jobs.events(job)[-1]["detail"], "public proof failed independent checks")
        with self.assertRaises(ValueError):
            salish._checked_job(jobs, job, self.spec)

    @skipUnless(os.getenv("CHART_BROWSER_TESTS") or os.getenv("CHART_CHANDLER_NATIVE"),
                "Set CHART_BROWSER_TESTS=1 with Chromium installed")
    def test_bound_local_annotation(self):
        from chart_chandler import human_review, proofs
        folder = self.root / "sample"
        pin = salish.build(folder)["review_sha256"]
        path = folder / "review.json"
        original_review = path.read_bytes()
        review = json.loads(original_review)
        names = list(review["sha256"])

        def attempt():
            salish.record(folder, pin, "test", "revise", "test fixture")

        alias = self.root / "alias"
        alias.symlink_to(folder, target_is_directory=True)
        with self.assertRaises(ValueError):
            salish.check_review(alias, pin)
        for revise in ("report", "same-job", "different files"):
            altered = json.loads(original_review)
            web = altered["evidence"]["web"]
            if revise == "report":
                web["qa"]["accepted"] = True
            elif revise == "same-job":
                web["repeat"] = web["primary"]
            else:
                altered["sha256"]["index.html"] = "0"*64
            save(path, altered)
            with self.assertRaises(ValueError):
                salish.check_review(folder, digest_bytes(path.read_bytes()))
        path.write_bytes(original_review)
        runs = folder / "runs"
        factory = Factory(runs)
        primary = review["evidence"]["print"]["primary"]
        self.assertTrue(all(row["state"] == "BLOCKED" for row in factory.jobs.recent()))
        self.assertFalse({"APPROVED", "ACCEPTED", "PACKAGED"} &
                         {e["state"] for e in factory.jobs.events(primary)})
        with self.assertRaises(ValueError):
            human_review.status(factory, primary)
        with self.assertRaises(ValueError):
            proofs.prepare(self.root / "package", runs, runs, path)
        spec = runs / primary / "spec.json"
        saved = spec.read_bytes()
        spec.write_bytes(saved + b" ")
        with self.assertRaises(ValueError):
            attempt()
        spec.write_bytes(saved)
        evaluation = runs / factory.jobs.status(primary)["outputs"]["evaluate"] / "evaluation.json"
        original_qa = evaluation.read_bytes()
        bad_qa = json.loads(original_qa)
        bad_qa["checks"][0]["verdict"] = "fail"
        save(evaluation, bad_qa)
        with self.assertRaises(ValueError):
            attempt()
        evaluation.write_bytes(original_qa)
        for name in [*names, "review.json"]:
            original = (folder / name).read_bytes()
            (folder / name).write_bytes(original + b"x")
            with self.assertRaises(ValueError):
                attempt()
            (folder / name).write_bytes(original)
        attempt()
        receipt = json.loads((folder / "decision.json").read_bytes())
        self.assertEqual(receipt["review_sha256"], pin)
        with self.assertRaises(FileExistsError):
            attempt()
        with self.assertRaises(FileExistsError):
            salish.build(folder)
