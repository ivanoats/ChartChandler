"""Direct operator backend tests using public synthetic areas and no task rosters."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers import atlas
from chart_chandler.renderers.print import press


class PressTests(TestCase):
    def test_standard_font_widths_and_character_boundary(self):
        face = press.Font("Helvetica")
        self.assertAlmostEqual(face.text_length("A B", fontsize=10), 16.12)
        with self.assertRaises(ValueError):
            face.text_length("不可", fontsize=12)
        with self.assertRaises(ValueError):
            press.font_names("unknown")

    def test_direct_painting_and_repeatability(self):
        cases = [
            ("reed-fen", "overview", "field", "folio", "round"),
            ("reed-fen", "overview", "transit", "frieze", "diamond"),
            ("pine-inlet", "series", "alpine", "frieze", "round"),
            ("pine-inlet", "series", "classic", "folio", "diamond"),
        ]
        for source, layout, edition, composition, symbols in cases:
            with self.subTest(edition=edition), TemporaryDirectory() as tmp:
                request = dict(geography={"source": source}, audience="Walkers",
                               purpose="Find stops along the route.", layout=layout, page_budget=3,
                               needs=["paper", "woodland", "monochrome"], imprint="neutral",
                               edition=edition, composition=composition, symbols=symbols,
                               pipeline="press", inks="alternative")
                spec, = drafts(propose(request))
                plan = plan_for(spec, json.loads(read(source, ROOT)))
                proofs = []
                with (patch.object(atlas.Plate, "draw", side_effect=AssertionError),
                      patch.object(atlas, "Sheets", side_effect=AssertionError),
                      patch.object(atlas, "Font", side_effect=AssertionError)):
                    for n in range(2):
                        folder = Path(tmp) / str(n)
                        folder.mkdir()
                        versions = atlas.render_atlas(spec, plan, folder, repair={"placement": "leaders"})
                        self.assertEqual(versions["press"], "1")
                        self.assertNotIn("reportlab", versions)
                        proofs.append({p.name: p.read_bytes() for p in folder.iterdir()})
                self.assertEqual(proofs[0], proofs[1])
                doc = PdfReader(folder / "atlas.pdf")
                self.assertEqual(doc.metadata.title, spec["title"])
                self.assertFalse(doc.metadata.producer)
                self.assertEqual(len(doc.pages), len(plan["pages"]))
                for i, page in enumerate(doc.pages, 1):
                    fonts = page["/Resources"]["/Font"]
                    for role, name in press.font_names(edition).items():
                        self.assertEqual(fonts["/" + role]["/BaseFont"], "/" + name)
                        self.assertEqual(fonts["/" + role]["/Subtype"], "/Type1")
                    self.assertIn("Not for navigation", page.extract_text())
                    self.assertIn(b" l ", page.get_contents().get_data())
                    with Image.open(folder / f"page-{i:02}.png") as png:
                        size = (2775, 2250) if layout == "overview" else (1875, 2775)
                        self.assertEqual(png.size, size)
                        self.assertEqual(set(png.info), {"dpi"})
