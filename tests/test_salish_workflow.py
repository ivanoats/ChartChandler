"""The single public source never enters the synthetic approval or packaging flow."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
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

    def test_bound_local_annotation(self):
        # Throwaway bytes exercise receipt integrity without a human approval.
        folder = self.root / "sample"
        folder.mkdir()
        names = ["atlas.pdf", "page-01.png", "index.html", "print-run.json", "web-run.json", "provenance.json"]
        for name in names:
            (folder / name).write_bytes(salish.data.load()[1] if name == "provenance.json" else name.encode())
        save(folder / "review.json", dict(version="san-juan-review-1", scope="local-review-only",
             sha256={n: digest_bytes((folder/n).read_bytes()) for n in names}))
        pin = digest_bytes((folder / "review.json").read_bytes())

        def attempt():
            salish.record(folder, pin, "test", "revise", "test fixture")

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
