"""Versioned intake must preserve old draft hashes and review authority."""
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from chart_chandler import human_review
from chart_chandler.api import create_app
from chart_chandler.contracts import ROOT, canonical, digest, mapspec_validator, save, validate, validator
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.workflow import Factory


class ReviewedMapSpec(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.answers = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
        self.proposal = propose(self.answers | {"min_width_m": 15.0})

    def test_canonical_download_and_legacy_api(self):
        app = create_app(ROOT / "spec/mapspec.schema.json", self.root / "registry.db")
        with TestClient(app, base_url="http://localhost") as api:
            path = "/v1/proposal-drafts"
            legacy = api.post(path, json=self.proposal).json()["drafts"]
            self.assertEqual(legacy, drafts(self.proposal))
            self.assertEqual(api.post(path + "?version=0.3", json=self.proposal).status_code, 422)
            docs = api.post(path + "?version=0.2", json=self.proposal).json()["documents"]
            self.assertEqual(len(docs), 2)
            for raw, old in zip(docs, legacy, strict=True):
                spec = json.loads(raw)
                self.assertEqual(spec["version"], "0.2")
                self.assertIn('"min_width_m":15.0', raw)
                self.assertEqual(canonical(spec).decode(), raw)
                self.assertEqual(resolve(spec), self.proposal)
                self.assertEqual(spec["restrictions"], old["restrictions"][:-1])
                self.assertEqual(canonical(spec["reviewed_proposal"]).decode(), old["restrictions"][-1])
                result = api.post("/v1/drafts", json=spec).json()
                self.assertEqual(result["spec_sha256"], digest(spec))
                self.assertEqual(result["state"], "NEEDS_APPROVAL")
                self.assertEqual(api.post("/v1/drafts", json=spec | {"restrictions":old["restrictions"]}).status_code, 422)
            self.assertEqual(api.get("/v1/recent").json(), [])

    def test_versioned_schema_selection_agrees_with_javascript(self):
        old = drafts(self.proposal)[0]
        paper, web = drafts(self.proposal, version="0.2")
        self.assertFalse(validator("mapspec").is_valid(paper))
        cases = [old, paper, web, paper | {"version":"0.1"}, old | {"version":"0.2"},
                 paper | {"version":"0.3"}, paper | {"id":"other"}, paper | {"synthetic":False}]
        binding = paper["reviewed_proposal"]
        for field in binding:
            cases.append(paper | {"reviewed_proposal":{k:v for k,v in binding.items() if k != field}})
        expected = [True] * 3 + [False] * (len(cases) - 3)
        self.assertEqual([mapspec_validator(spec).is_valid(spec) for spec in cases], expected)
        results = subprocess.check_output(["node", "scripts/parity.mjs"], cwd=ROOT, input=canonical(cases))
        self.assertEqual(json.loads(results), expected)

    def test_reject_mixed_versions_and_stale_bindings(self):
        old = drafts(self.proposal)[0]
        paper, web = drafts(self.proposal, version="0.2")
        binding = paper["reviewed_proposal"]
        for spec in (old | {"version":"0.2"}, paper | {"version":"0.1"}, paper | {"id":"other"},
                     paper | {"reviewed_proposal":binding | {"extra":1}}):
            with self.assertRaises(ValueError):
                validate("mapspec", spec)
        for key, value in (("proposal_sha256", "0"*64), ("scale", 20000), ("page_count", 3)):
            with self.assertRaises(ValueError):
                resolve(paper | {"reviewed_proposal":binding | {key:value}})
        binding["answers"].clear()
        self.assertEqual(resolve(web), self.proposal)

    def test_installed_worker_refuses_web_without_claiming_an_existing_job(self):
        factory = Factory(self.root)
        web = drafts(self.proposal, version="0.2")[1]
        entry = factory.store.create(web)
        grant = factory.authority.approve(entry["id"], digest(web), "TEST DOUBLE")
        job = factory.enqueue(grant["id"])
        before = factory.jobs.events(job)
        with patch("chart_chandler.workspace.INSTALLED", True):
            with self.assertRaisesRegex(ValueError, "source checkout"):
                factory.work(job)
        self.assertEqual(factory.jobs.events(job), before)
        self.assertEqual(factory.jobs.status(job)["state"], "APPROVED")

    def test_print_worker_and_revision_keep_the_reviewed_version(self):
        factory = Factory(self.root / "runs")
        paper = drafts(propose(self.answers), version="0.2")[0]
        entry = factory.store.create(paper)
        grant = factory.authority.approve(entry["id"], digest(paper), "TEST DOUBLE")
        job = factory.enqueue(grant["id"])
        result = factory.work(job)
        self.assertIn("evidence", result["outputs"])
        packet = self.root / "packet"
        human_review.prepare(factory, job, packet)
        form = human_review.read_json(packet / "template.json")
        form.update(decision="repair", reason="Synthetic review", revision="Allow an extra sheet")
        form["dimensions"] = {key:"Synthetic observation" for key in form["dimensions"]}
        save(self.root / "decision.json", form)
        with patch.object(human_review, "_identity", return_value="Simulated reviewer for version tests"):
            result = human_review.record(factory, job, packet, self.root / "decision.json", confirm_owner_review=True)
        kwargs = dict(receipt_sha256=result["receipt_sha256"], response="Use three sheets")
        with self.assertRaisesRegex(ValueError, "changed draft"):
            human_review.revise(factory, job, propose(self.answers), **kwargs)
        changed = propose(self.answers | {"page_budget":3})
        successor = human_review.revise(factory, job, changed, **kwargs)
        self.assertEqual(successor["spec"], drafts(changed, version="0.2")[0])
        self.assertEqual(successor["state"], "NEEDS_APPROVAL")
