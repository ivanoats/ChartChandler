"""Producer checks for the full-size comparison specimens."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pdfplumber

from chart_chandler.contracts import digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers.print import design_board


def example(*, alpine=False, layout="series"):
    answers = dict(geography={"source": "juniper-wash"}, audience="Walk leaders",
                   purpose="Locate where the path crosses water.", layout=layout, page_budget=2, needs=["paper", "water"])
    options = []
    for edition, casing, symbols, composition, inks, large in (
            ("alpine" if alpine else "field", 5 if alpine else 4.5, "round", "folio", "standard", False),
            ("classic", 5.5, "diamond", "frieze", "alternative", True),
            ("transit", 6, "round", "frieze", "standard", True)):
        request = dict(answers, imprint="neutral", pipeline="press", edition=edition, symbols=symbols,
                       composition=composition, inks=inks)
        if large:
            request["needs"] = [*answers["needs"], "large_type"]
        spec, = drafts(propose(request), version="0.2")
        treatment = dict(casing_pt=casing, trail_pt=2.5, stream_pt=1.1, title_pt=30 if composition == "folio" else 21)
        options.append(dict(spec=spec, spec_sha256=digest(spec), treatment=treatment,
                            reasons=dict(emphasis="Use the narrow trail casing to expose more of each stream crossing.",
                                         labels="Keep every stop. Inspect the placement of longer labels.")))
    return dict(version="design-2", options=options, confirmed_answers=answers)


class DesignProof(TestCase):
    def test_repeatable_single_sheet_with_physical_marks(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        record = example()
        path = root / "comparison.pdf"
        design_board.write(record, path)
        design_board.write(record, root / "again.pdf")
        self.assertEqual(path.read_bytes(), (root / "again.pdf").read_bytes())
        with self.assertRaises(FileExistsError):
            design_board.write(record, path)
        with pdfplumber.open(path) as doc:
            page, = doc.pages
            self.assertEqual((page.width, page.height), (792, 612))
            captions = page.extract_text()
            self.assertIn("sample label are invented", captions)
            self.assertNotIn("Preflight excluded", captions)
            for idx, option in enumerate(record["options"], 1):
                self.assertIn(f"option-{idx}.mapspec.json", captions)
                self.assertIn(option["spec_sha256"][:12], captions)
            self.assertTrue(all(27 < c["x0"] < c["x1"] < 765 and 20 < c["top"] < c["bottom"] < 590
                                for c in page.chars))
            marks = [c for c in page.chars if 149 < c["top"] < 257]
            self.assertEqual({(c["fontname"], c["size"]) for c in marks},
                             {("Helvetica-Bold", 11), ("Times-Bold", 14), ("Helvetica-Bold", 14)})
            weights = {c["linewidth"] for c in page.curves}
            self.assertTrue({2.5, 4.5, 5.5, 6, 5.25, 4.2, .55, 1.1} <= weights)

    def test_one_column_and_long_brief(self):
        record = example()
        record["options"] = record["options"][:1]
        record["confirmed_answers"]["purpose"] = "L" * 600
        record["confirmed_answers"]["audience"] = "読者"
        path = Path(self.enterContext(TemporaryDirectory())) / "one.pdf"
        design_board.write(record, path)
        with pdfplumber.open(path) as doc:
            self.assertTrue(all(c["x1"] < 765 for c in doc.pages[0].chars))
            self.assertIn("...", doc.pages[0].extract_text())
            self.assertIn("See the full text", doc.pages[0].extract_text())
        with self.assertRaises(ValueError):
            design_board.write(dict(record, options=[]), path.with_suffix(".other"))

    def test_alpine_and_rejected_design_notice(self):
        record = example(alpine=True)
        record["rejections"] = [{"edition": "field"}]
        record["options"] = record["options"][:2]
        record["options"][0]["spec"]["title"] = "山道"
        path = Path(self.enterContext(TemporaryDirectory())) / "alpine.pdf"
        design_board.write(record, path)
        with pdfplumber.open(path) as doc:
            page, = doc.pages
            text = page.extract_text()
            self.assertIn("See draft for title", text)
            self.assertIn("Preflight excluded 1 design. See designs.json", text)
            self.assertIn("Tree symbols", text)
            self.assertIn("2.5 pt trail", text)
            self.assertIn("1.1 pt stream", text)
            self.assertTrue(any(c["fontname"] == "Helvetica-BoldOblique" and c["size"] == 11 for c in page.chars))
            self.assertTrue(any(c["linewidth"] == 5 for c in page.curves))

    def test_long_title_stays_left_of_reader_brief(self):
        record = example()
        record["options"][0]["spec"]["title"] = "W" * 150
        path = Path(self.enterContext(TemporaryDirectory())) / "title.pdf"
        design_board.write(record, path)
        with pdfplumber.open(path) as doc:
            page, = doc.pages
            self.assertTrue(all(c["x1"] < 262 for c in page.chars if c["fontname"] == "Times-Roman" and c["top"] < 90))
            self.assertIn("...", page.extract_text())

    def test_fitting_last_lines_keep_their_full_text(self):
        record = example()
        # 424.83 pt fits the 428 pt column, but appending an ellipsis would not.
        last = "M" * 51
        record["confirmed_answers"].update(purpose="First line " + last, audience=last)
        path = Path(self.enterContext(TemporaryDirectory())) / "text.pdf"
        design_board.write(record, path)
        with pdfplumber.open(path) as doc:
            text = doc.pages[0].extract_text()
            self.assertEqual(text.count(last), 2)
            self.assertNotIn("...", text)

    def test_page_diagram_follows_press_dimensions_including_bleed(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        scale = 62 / 666
        for layout, width, height in (("overview", 666, 540), ("series", 450, 666)):
            path = root / f"{layout}.pdf"
            design_board.write(example(layout=layout), path)
            with self.subTest(layout=layout), pdfplumber.open(path) as doc:
                diagrams = [r for r in doc.pages[0].rects if abs(r["top"]-332) < .001]
                self.assertEqual(len(diagrams), 6)  # Three page fills and their borders
                for mark in diagrams:
                    self.assertAlmostEqual(mark["width"], width*scale, places=3)
                    self.assertAlmostEqual(mark["height"], height*scale, places=3)
