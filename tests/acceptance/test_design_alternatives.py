"""A6. Same geography and page budget, different reader needs. No live agents."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate import diversity_marks, editions, pdf, planned
from chart_chandler.intake import propose
from chart_chandler.runner.review_inputs import verified
from chart_chandler.workflow import Factory


def brief(woodland):
    common = dict(geography=dict(source="juniper-wash"), page_budget=2, medium="print")
    if woodland:
        return dict(common, purpose="Distinguish woodland edges and read stop names on the trail.",
                    audience="Older nature club members", needs=["paper", "woodland", "large_type"])
    return dict(common, purpose="Find stream crossings along the trail.",
                audience="Walk leaders", needs=["paper", "water"])


class DesignAlternatives(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.factory = Factory(self.root / "jobs")

    def choice(self, woodland):
        answers = brief(woodland)
        offer = design.offer(propose(deepcopy(answers)), self.root / ("woods" if woodland else "water"),
                             explore=True)
        self.assertEqual(offer["version"], "design-2")
        self.assertEqual(offer["confirmed_answers"], answers)
        self.assertTrue(1 <= len(offer["options"]) <= 3)
        features = json.loads((ROOT / "fixtures/juniper-wash.geojson").read_bytes())["features"]
        for row in offer["options"]:
            spec = row["spec"]
            self.assertEqual(row["omissions"], [])
            self.assertCountEqual([layer["id"] for layer in spec["layers"] if layer["required"]],
                                  [f["id"] for f in features])
            self.assertEqual(row["spec_sha256"], digest(spec))
            # Reconstruct the reader constraints and palette from A6 pins.
            request = planned.binding(spec)
            self.assertEqual(request["scale"], 30000)
            self.assertEqual(request["page_count"], 2)
            actual = request["answers"]
            for field in ("purpose", "audience", "medium", "page_budget", "geography"):
                self.assertEqual(actual[field], answers[field])
            self.assertTrue(set(answers["needs"]) <= set(actual["needs"]))
            treatment = row["treatment"]
            self.assertEqual(request["label_pt"], treatment["stop_type_pt"])
            self.assertEqual(actual["composition"], treatment["composition"])
            self.assertEqual(actual["edition"], treatment["edition"])
            self.assertEqual(editions.EDITION[actual["edition"]][2], treatment["casing_pt"])
            self.assertEqual((treatment["trail_pt"], treatment["stream_pt"]), (2.5, 1.1))
            if woodland:
                self.assertEqual(request["label_pt"], 14)
            self.assertEqual(row["repair"]["moves"], ["alternates", "leaders"])
        return offer

    def draw(self, row):
        spec = row["spec"]
        entry = self.factory.store.create(spec)
        approval = self.factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE")
        job = self.factory.enqueue(approval["id"])
        state = self.factory.work(job)
        self.assertEqual(state["state"], "BLOCKED")
        self.assertIn("evidence", state["outputs"], state)
        with self.factory.jobs.snapshot() as db:
            current = verified(self.factory, job, db)
        self.assertEqual(current["spec"], spec)
        report = current["original"]
        self.assertFalse(report["accepted"])
        results = {check["id"]: check["verdict"] for check in report["checks"]}
        self.assertEqual(set(results), set(spec["acceptance_checks"]))
        for name in ("GEO-01", "GEO-02", "PRT-02", "PRT-03", "LBL-01"):
            self.assertIn(name, results)
        for name, verdict in results.items():
            self.assertEqual(verdict, "unverified" if name in {"RUN-01", "VIS-01"} else "pass", name)

        # Re-read the final PDF. A6 measures ink paths against every visible
        # class clipped from the original GeoJSON, and checks symbols by anchor.
        files = current["inputs"]
        marks = diversity_marks.measure(spec, files["render"], files["source"])
        self.assertEqual(len(marks["pages"]), 2)
        with pdf.open(files["render"] / "atlas.pdf") as document:
            for sheet in document:
                titles = [s for s in sheet.marks.spans if s["text"] == spec["title"]]
                self.assertEqual(len(titles), 1)
                self.assertEqual(titles[0]["font"], row["treatment"]["title_face"])
                self.assertAlmostEqual(titles[0]["size"], row["treatment"]["title_pt"], delta=.01)
        for page in marks["pages"]:
            self.assertEqual(page["shape"], row["treatment"]["stop_symbol"])
            self.assertEqual(page["symbols"].keys(), page["labels"].keys())
        return marks

    def test_top_choices_change_printed_design_without_changing_geography(self):
        water, woodland = (self.draw(self.choice(task)["options"][0]) for task in (False, True))
        self.assertNotEqual(water["palette"]["route"], woodland["palette"]["route"])
        for a, b in zip(water["pages"], woodland["pages"], strict=True):
            self.assertEqual(a["symbols"].keys(), b["symbols"].keys())
            # A different hue or a changed digest alone cannot satisfy the comparison.
            self.assertTrue(a["shape"] != b["shape"] or abs(a["frame"][1] - b["frame"][1]) > .01)

    def test_no_silent_layer_omission_or_extra_repair_authority(self):
        offer = self.choice(False)
        row = offer["options"][0]
        spec = row["spec"]
        approval = self.factory.authority.approve(self.factory.store.create(spec)["id"], digest(spec), "TEST DOUBLE")
        changed = deepcopy(offer)
        altered = changed["options"][0]
        removed = altered["spec"]["layers"].pop()
        altered["omissions"] = [removed["id"]]
        altered["spec_sha256"] = digest(altered["spec"])
        self.assertFalse(self.factory.authority.verify(altered["spec"], approval))
        with self.assertRaises(ValueError):
            design.binding(changed, altered["spec_sha256"])
        expanded = deepcopy(offer)
        expanded["options"][0]["repair"]["moves"].append("drop_stop")
        with self.assertRaises(ValueError):
            design.binding(expanded, digest(spec))
        models = dict(visual=True, critic="scripted-critic", repair="scripted-repair")
        for version in ("design-2", "design-1"):
            # Relabeling a new offer as a legacy one cannot bypass reconstruction.
            with self.subTest(version=version), self.assertRaises(ValueError):
                self.factory.approve_agents(approval["id"], "TEST DOUBLE",
                                            design=expanded | {"version": version}, **models)
        grant = self.factory.approve_agents(approval["id"], "TEST DOUBLE", design=offer, **models)
        self.assertTrue(self.factory.authority.verify_agents(spec, grant))
        self.assertEqual(grant["design_sha256"], digest(offer))
