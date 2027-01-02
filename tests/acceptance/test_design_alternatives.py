"""A6. Same geography and page budget, different reader needs. No live agents."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pdfplumber

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate import diversity_marks, editions, pdf, planned
from chart_chandler.intake import propose
from chart_chandler.renderers.print import design_board
from chart_chandler.runner.review_inputs import verified
from chart_chandler.workflow import Factory


def brief(woodland):
    common = dict(geography=dict(source="juniper-wash"), page_budget=2, medium="print")
    if woodland:
        return dict(common, purpose="Distinguish woodland edges and read stop names on the trail.",
                    audience="Older nature club members", needs=["paper", "woodland", "large_type"])
    return dict(common, purpose="Find stream crossings along the trail.",
                audience="Walk leaders", needs=["paper", "water"])


def stroke(width, color):
    return round(width, 2), bytes(round(c*255) for c in color).hex()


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
        self.assertEqual(len(offer["options"]), 3)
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
            self.assertEqual(actual, answers | row["proposed_additions"])
            if "needs" in row["proposed_additions"]:
                self.assertNotIn("large_type", answers["needs"])
                self.assertEqual(actual["needs"], [*answers["needs"], "large_type"])
                self.assertEqual(request["label_pt"], 14)
            else:
                self.assertEqual(actual["needs"], answers["needs"])
            treatment = row["treatment"]
            self.assertEqual(request["label_pt"], treatment["stop_type_pt"])
            self.assertEqual(actual["composition"], treatment["composition"])
            self.assertEqual(actual["edition"], treatment["edition"])
            self.assertEqual(editions.EDITION[actual["edition"]][2], treatment["casing_pt"])
            self.assertEqual((treatment["trail_pt"], treatment["stream_pt"]), (2.5, 1.1))
            if woodland:
                self.assertEqual(request["label_pt"], 14)
            self.assertEqual(row["repair"]["moves"], ["alternates", "leaders"])
        self.assertEqual(sum("needs" in row["proposed_additions"] for row in offer["options"]),
                         0 if woodland else 1)
        return offer

    def specimens(self, offer, filename):
        path = self.root / filename
        design_board.write(offer, path)
        samples = []
        with pdfplumber.open(path) as doc:
            self.assertEqual(len(doc.pages), 1)
            sheet = doc.pages[0]
            for left in (32, 281, 530):
                # Read the full-size swatch alone, excluding the layout sketch and key.
                chars = [c for c in sheet.chars if left <= c["x0"] < left+230 and 149 < c["top"] < 257]
                self.assertEqual("".join(c["text"] for c in chars), "Sample stop")
                fonts = {(c["fontname"], round(c["size"], 2)) for c in chars}
                lines = [stroke(c["linewidth"], c["stroking_color"]) for c in sheet.curves
                         if left <= c["x0"] < left+230 and 149 < c["top"] < 257
                         and c["stroke"] and c["linewidth"] in (1.1, 2.5)]
                self.assertCountEqual([width for width, rgb in lines], [1.1, 2.5])
                samples.append((fonts, set(lines)))
        return samples

    def draw(self, row, sample, pages=2):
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
        self.assertEqual(len(marks["pages"]), pages)
        features = json.loads((ROOT / spec["sources"][0]["uri"]).read_bytes())["features"]
        names = {f["properties"]["name"] for f in features if f["properties"]["kind"] == "stop"}
        fonts, lines = sample
        with pdf.open(files["render"] / "atlas.pdf") as document:
            for sheet in document:
                strokes = {stroke(d["width"], d["color"]) for d in sheet.get_drawings()
                           if d["stroke_opacity"] and d["items"][0][0] == "l"}
                self.assertLessEqual(lines, strokes)
                stops = {(s["font"], round(s["size"], 2)) for s in sheet.marks.spans if s["text"] in names}
                self.assertEqual(stops, fonts)
                self.assertEqual(stops, {(row["treatment"]["stop_face"], row["treatment"]["stop_type_pt"])})
                titles = [s for s in sheet.marks.spans if s["text"] == spec["title"]]
                self.assertEqual(len(titles), 1)
                self.assertEqual(titles[0]["font"], row["treatment"]["title_face"])
                self.assertAlmostEqual(titles[0]["size"], row["treatment"]["title_pt"], delta=.01)
        for page in marks["pages"]:
            self.assertEqual(page["shape"], row["treatment"]["stop_symbol"])
            self.assertEqual(page["symbols"].keys(), page["labels"].keys())
        return marks

    def test_choices_change_printed_design_without_changing_geography(self):
        offers = {"water": self.choice(False), "woodland": self.choice(True)}
        treatments = [row["treatment"] for offer in offers.values() for row in offer["options"]]
        self.assertEqual({t["edition"] for t in treatments}, {"classic", "field", "alpine", "transit"})
        self.assertEqual({t["lettering"] for t in treatments}, {"classic", "compositor"})
        top = {}
        for case, offer in offers.items():
            samples = self.specimens(offer, f"board-{case}.pdf")
            ranks = [self.draw(row, sample) for row, sample in zip(offer["options"], samples, strict=True)]
            for pages in zip(*(rank["pages"] for rank in ranks), strict=True):
                self.assertEqual(len({(p["shape"], round(p["frame"][1], 2)) for p in pages}), 3)
                for page in pages[1:]:
                    self.assertEqual(page["symbols"].keys(), pages[0]["symbols"].keys())
            top[case] = ranks[0]
        water = top["water"]
        woodland = top["woodland"]
        self.assertNotEqual(water["palette"]["route"], woodland["palette"]["route"])
        for a, b in zip(water["pages"], woodland["pages"], strict=True):
            self.assertEqual(a["symbols"].keys(), b["symbols"].keys())
            # A different hue or a changed digest alone cannot satisfy the comparison.
            self.assertTrue(a["shape"] != b["shape"] or abs(a["frame"][1] - b["frame"][1]) > .01)

    def test_copper_vale_overview(self):
        answers = dict(geography=dict(source="copper-vale"), needs=["orientation", "paper"],
                       medium="print", page_budget=1, layout="overview", purpose="Find trail stops.",
                       audience="First time visitors")
        offer = design.offer(propose(answers), self.root / "copper", explore=True)
        row = offer["options"][0]
        self.assertEqual(row["spec"]["sources"][0]["uri"], "fixtures/copper-vale.geojson")
        self.assertEqual(planned.binding(row["spec"])["scale"], 25000)
        marks = self.draw(row, self.specimens(offer, "overview.pdf")[0], pages=1)
        self.assertEqual(len(marks["pages"][0]["symbols"]), 8)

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
