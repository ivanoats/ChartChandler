"""Independent S13 diversity and presentation checks. Never embed the holdout answers."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from PIL import Image, PngImagePlugin
from reportlab.pdfgen.canvas import Canvas
from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString

from chart_chandler.contracts import ROOT, canonical
from chart_chandler.evaluate import atlas, pilot_oracle as oracle
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts


class DiversityControls(TestCase):
    def test_all_extra_sources_are_independent_of_previous_areas(self):
        self.assertEqual(len(atlas.PILOT_PINS), 12)
        self.assertEqual(len(set(atlas.PILOT_PINS.values())), 12)
        sources = [oracle._source(Path(uri).stem) for uri in atlas.PINS]
        oracle._distinct(sources)
        for uri in atlas.PILOT_PINS:
            self.assertTrue(atlas.registered(dict(id="planned-example", medium="print"), uri))
            self.assertFalse(atlas.registered(dict(id="trial-example", medium="print"), uri))
            self.assertFalse(atlas.registered(dict(id="planned-example", medium="web"), uri))

    def test_disguised_repeat_or_shared_stop_is_rejected(self):
        route = LineString([(0, 0), (1, 4), (3, 1), (6, 7)])
        source = ({"Hawthorn"}, route, {})
        clone = translate(rotate(scale(route, 2, -2), 27), 600, 450)
        for altered in (clone, clone.reverse()):
            with self.assertRaisesRegex(ValueError, "Repeated route"):
                oracle._distinct([source, ({"Elm"}, altered, {})])
        with self.assertRaisesRegex(ValueError, "Reused stop"):
            oracle._distinct([source, ({"  HAWTHORN "}, route, {})])


@skipUnless((ROOT / "fixtures/oracles/s13-masked.json").is_file(), "Private masked roster")
class MaskedHoldouts(TestCase):
    def test_balanced_rehearsal_has_one_task_per_source_and_no_answers_in_intake(self):
        tasks = oracle.masked_cases()
        self.assertEqual(Counter(t["correct"] for t in tasks), dict.fromkeys(range(4), 3))
        self.assertEqual(Counter(t["scale"] for t in tasks), dict.fromkeys((20000, 25000, 30000, 40000), 3))
        self.assertEqual(Counter(t["requirements"]["page_budget"] for t in tasks), {1: 6, 2: 6})
        self.assertEqual(len({t["requirements"]["geography"]["source"] for t in tasks}), 12)
        for task in tasks:
            answers = task["requirements"]
            self.assertEqual(answers["imprint"], "neutral")
            proposal = propose(answers)
            spec, = drafts(proposal)
            self.assertEqual(spec["medium"], "print")
            self.assertEqual(proposal["design"]["scale"], task["scale"])
            self.assertEqual(proposal["design"]["page_count"], answers["page_budget"])
            self.assertEqual(json.loads(spec["restrictions"][-1])["answers"], answers)
            for secret in (task["question"], task["rationale"], task["choices"][task["correct"]]):
                self.assertNotIn(secret.encode(), canonical(answers))

    def test_wrong_key_repeated_area_and_roster_change_fail(self):
        roster = json.loads((ROOT / "fixtures/oracles/s13-masked.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "twelve different"):
            oracle._check([dict(roster[0], source=roster[1]["source"]), *roster[1:]], masked=True)
        for row in roster:
            with self.subTest(brief=row["id"]), self.assertRaisesRegex(ValueError, "pilot key"):
                oracle._check([dict(r, correct=(r["correct"] + 1) % 4) if r is row else r
                               for r in roster], masked=True)
        root = Path(self.enterContext(TemporaryDirectory()))
        (root / "fixtures/oracles").mkdir(parents=True)
        (root / "fixtures/oracles/s13-masked.json").write_bytes(canonical(roster) + b" ")
        with patch.object(oracle, "ROOT", root), self.assertRaisesRegex(ValueError, "holdouts"):
            oracle.masked_cases()


class NeutralImprintTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.title = "Fictional place"
        self.heading = "ROUTE OVERVIEW"
        self.texts = [self.heading, "Synthetic test data", "Fictional geography / Not for navigation"]
        self.pdf()
        self.png()

    def pdf(self, author=""):
        canvas = Canvas(str(self.folder / "atlas.pdf"))
        canvas.setTitle(self.title)
        canvas.setAuthor(author)
        canvas.setCreator("")
        canvas.setProducer("")
        canvas.drawString(12, 50, self.heading)
        canvas.save()
        # Strip the ReportLab banner for this independent minimal metadata fixture.
        from pypdf import PdfWriter
        path = self.folder / "atlas.pdf"
        writer = PdfWriter(clone_from=path)
        writer.write(path)

    def png(self, identifying=False):
        info = PngImagePlugin.PngInfo()
        if identifying:
            info.add_text("Software", "Unexpected publisher", zip=True)
        Image.new("RGB", (40, 40)).save(self.folder / "page-01.png", pnginfo=info, dpi=(300, 300))

    def check(self, texts):
        atlas.check_imprint(self.folder, [dict(page=1, text=texts)], self.title, "overview")

    def test_identifying_header_or_missing_caution_fails(self):
        self.check(self.texts)
        for changed in (["Publisher / ROUTE OVERVIEW", *self.texts[1:]], self.texts[:-1],
                        self.texts + ["CHART", "CHANDLER"], self.texts + ["deterministic"]):
            with self.assertRaises(ValueError):
                self.check(changed)

    def test_author_and_raster_metadata_are_independent_failures(self):
        self.pdf("Unexpected publisher")
        with self.assertRaisesRegex(ValueError, "PDF metadata"):
            self.check(self.texts)
        self.pdf()
        self.png(identifying=True)
        with self.assertRaisesRegex(ValueError, "PNG metadata"):
            self.check(self.texts)
