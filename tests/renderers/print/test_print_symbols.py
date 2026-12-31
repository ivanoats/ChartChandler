"""ReportLab print regressions for map and key symbols."""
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
class PrintSymbolTests(TestCase):
    def test_symbols_in_map_and_key_and_across_sheets(self):
        for area, family, layout, style, needs in (
            ("willow-sound", "overview", "folio", "transit", ["woodland", "monochrome"]),
            ("elm-hills", "series", "frieze", "classic", ["water"]),
        ):
            for symbols in ("round", "diamond"):
                with self.subTest(area=area, symbols=symbols), TemporaryDirectory() as tmp:
                    req = dict(purpose="Compare stops along the trail.", audience="Day walkers", needs=needs,
                               geography=dict(source=area), layout=family, page_budget=3, composition=layout,
                               edition=style, imprint="neutral", pipeline="reportlab", inks="alternative",
                               symbols=symbols)
                    spec, = drafts(propose(req))
                    atlas = plan_for(spec, json.loads(read(area, ROOT)))
                    render_atlas(spec, atlas, Path(tmp), repair={"placement": "leaders"})
                    with pdfplumber.open(Path(tmp, "atlas.pdf")) as pdf:
                        for page, plan in zip(pdf.pages, atlas["pages"], strict=True):
                            self.check_markers(page, len(plan["stops"]), symbols)
                            self.check_contours(page, symbols, spec["style"]["palette"]["contour"])

    def check_markers(self, page, stops, symbols):
        shapes = [m for m in page.curves if abs(m["width"]-8) < .01 and abs(m["height"]-8) < .01]
        painted = [m for m in shapes if m["fill"]]
        self.assertEqual(len(painted), stops+1)
        if symbols == "round":
            self.assertTrue(all(any(op[0] == "c" for op in m["path"]) for m in painted))
            return
        halos = [m for m in shapes if m["stroke"]]
        self.assertEqual(len(halos), stops)
        self.assertTrue(all(m["linewidth"] == 1.4 and not m["fill"] for m in halos))
        self.assertTrue(all(not m["stroke"] and [op[0] for op in m["path"]] == list("mllllh")
                            for m in painted))
        for halo in halos:
            fill, = [m for m in painted if m["pts"] == halo["pts"]]
            self.assertLess(shapes.index(halo), shapes.index(fill))

    def check_contours(self, page, symbols, color):
        ink = tuple(bytes.fromhex(color[1:]))
        strokes = [m for m in page.lines + page.curves if m["stroke"] and m["linewidth"] == .4
                   and tuple(round(c*255) for c in m["stroking_color"]) == ink]
        self.assertGreater(len(strokes), 1)
        if symbols == "round":
            self.assertTrue(all(not m["dash"] for m in strokes))
            return
        self.assertTrue(all(m["dash"][0] == [3, 1.5] and 0 <= m["dash"][1] < 4.5 for m in strokes))
        key, = [m for m in strokes if abs(m["width"]-13) < .01 and m["height"] == 0]
        self.assertEqual(key["dash"][1], 0)
        self.assertTrue(any(m["dash"][1] > 0 for m in strokes))
