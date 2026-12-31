"""Producer regressions for the upper legend and graduated neatline."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

import pdfplumber

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers.atlas import FONT_DIR, render_atlas


@skipUnless((FONT_DIR / "Arial Bold.ttf").is_file(), "macOS atlas typefaces")
class FriezeTests(TestCase):
    def test_full_bar_intervals_and_safe_text_in_both_frame_sizes(self):
        for source, family, edition in (("reed-fen", "overview", "classic"),
                                        ("willow-sound", "overview", "alpine"),
                                        ("pine-inlet", "series", "transit"),
                                        ("elm-hills", "series", "field")):
            with self.subTest(edition=edition), TemporaryDirectory() as folder:
                request = dict(geography={"source": source}, audience="Walkers",
                               purpose="Compare named stops.", layout=family, page_budget=3,
                               needs=["paper", "woodland"], imprint="neutral",
                               edition=edition, composition="frieze")
                spec, = drafts(propose(request))
                atlas = plan_for(spec, json.loads(read(source, ROOT)))
                render_atlas(spec, atlas, Path(folder), repair={"placement": "leaders"})
                with pdfplumber.open(Path(folder, "atlas.pdf")) as doc:
                    for n, page in enumerate(doc.pages, 1):
                        left = 63 if n % 2 else 36
                        w, h = atlas["pages"][n-1]["frame_pt"]
                        self.assertTrue(all(36 <= c["top"] and c["bottom"] <= h+162
                                            for c in page.chars))
                        self.assertIn("Woodland", page.crop((left, 96, left+w+1, 122)).extract_text())
                        bar, = [line for line in page.lines if line["top"] == line["bottom"] == 82]
                        for y in (124, h+130):
                            marks = [r for r in page.rects if r["top"] == y]
                            self.assertEqual(len(marks) % 2, 1)
                            self.assertAlmostEqual(marks[0]["x0"] + marks[-1]["x1"], 2*left+w, places=3)
                            for i, mark in enumerate(marks):
                                self.assertAlmostEqual(mark["width"], bar["width"], places=3)
                                self.assertEqual(mark["fill"], i % 2 == 0)
