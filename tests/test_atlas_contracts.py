"""The synthetic atlas profile extends four records without widening Meridian Reach."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from chart_chandler.contracts import ROOT, digest, validator
from chart_chandler.design.briefs import draft
from chart_chandler.workflow import Factory


class ScopeTests(TestCase):
    def test_schema_resolution_matches_typescript_tool(self):
        schemas = json.loads(subprocess.check_output(["node", "scripts/atlas-types.mjs", "--schemas"], cwd=ROOT))
        self.assertEqual(set(schemas), {"source-manifest", "candidate-manifest", "design-plan", "style-profile"})
        for kind, schema in schemas.items():
            self.assertEqual(schema, validator("v0.3-atlas/" + kind).schema)
            self.assertNotIn("contract_profile", validator("v0.3/" + kind).schema["properties"])

    def test_id_prefix_alone_does_not_change_legacy_adapter(self):
        with TemporaryDirectory() as tmp:
            factory = Factory(Path(tmp))
            spec = json.loads((ROOT/"examples/fictional-web.json").read_bytes())
            entry = factory.store.create(dict(spec, status="draft", id="trial-other"))
            approval = factory.authority.approve(entry["id"], entry["spec_sha256"], "Example operator")
            job = factory.enqueue(approval["id"])
            self.assertEqual(factory.jobs.version(job), "factory-0.3.1")

    def test_legacy_worker_and_operator_approval_cannot_invoke_trial(self):
        with TemporaryDirectory() as tmp:
            factory = Factory(Path(tmp))
            entry = factory.store.create(draft("copper-vale-woodland", "print"))
            approval = factory.authority.approve(entry["id"], entry["spec_sha256"], "Example operator")
            for pending in (True, False):
                with self.assertRaises(ValueError):
                    factory.enqueue(approval["id"], pending=pending)
            self.assertEqual(factory.jobs.recent(), [])


@skipUnless(os.getenv("CHART_ATLAS_TRIAL_RUNS"), "Needs a complete worker trial")
class TrialContracts(TestCase):
    def test_structural_parity_and_profile_separation(self):
        root = Path(os.environ["CHART_ATLAS_TRIAL_RUNS"])
        entries = json.loads((root/"jobs.json").read_bytes())
        corpus = []
        expected = []
        for kind in ("source-manifest", "candidate-manifest", "design-plan", "style-profile"):
            schema = validator("v0.3-atlas/"+kind)
            cases = []
            for row in entries:
                path, = (root/row["job"]/"attempts").glob("*/artifacts/"+kind+".json")
                original = json.loads(path.read_bytes())
                invalid = dict(original, contract_profile="other")
                base = {k:v for k,v in original.items() if k != "contract_profile"}
                self.assertFalse(validator("v0.3/"+kind).is_valid(base))
                cases.extend([original, invalid, base, dict(original, unknown=True)])
            expected.append([schema.is_valid(c) for c in cases])
            self.assertEqual(expected[-1], [True, False, False, False]*24)
            corpus.append(dict(schema=schema.schema, cases=cases))
        actual = subprocess.run(["node", "scripts/s9-parity.mjs"], cwd=ROOT, input=json.dumps(corpus),
                                text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(actual.stdout), expected)

    def test_relinked_design_change_fails_even_with_valid_overlay(self):
        from chart_chandler.s9 import SELECTION, check_selection
        root = Path(os.environ["CHART_ATLAS_TRIAL_RUNS"])
        item = json.loads((root/"jobs.json").read_bytes())[0]
        job = root/item["job"]
        folder, = (job/"attempts").glob("*/artifacts/design-plan.json")
        records = {k:json.loads((folder.parent/(k+".json")).read_bytes()) for k in SELECTION}
        spec, approval = (json.loads((job/n).read_bytes()) for n in ("spec.json", "approval.json"))
        opts = dict(root=ROOT, references=folder.parent/"references")
        check_selection(spec, approval, records, **opts)
        profile = records["style-profile"]
        profile["scales"] = [40000]
        design = records["design-plan"]
        design["scale"] = 40000
        for ref in design["upstream"]:
            if ref["type"] == "style-profile":
                ref["sha256"] = digest(profile)
        with self.assertRaisesRegex(ValueError, "Changed atlas selection"):
            check_selection(spec, approval, records, **opts)
