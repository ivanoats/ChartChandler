"""Folio composition producer checks on neutral print jobs."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from pypdf import PdfReader

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers.atlas import FONT_DIR, render_atlas
from chart_chandler.renderers.print.folio import _banks


class FolioTests(TestCase):
    def test_clipping_does_not_create_shorelines_on_frame_edges(self):
        ring = [(0, 1), (4, 2), (10, 0), (10, 6), (2, 7), (0, 6), (0, 1)]
        self.assertEqual(list(_banks(ring, (10, 7))), [ring[:3], ring[3:6]])
        lake = [(1, 1), (3, 3), (3, 1), (1, 1)]
        self.assertEqual(list(_banks(lake, (10, 7))), [lake])
        whole = [(0, 0), (0, 7), (10, 7), (10, 0), (0, 0)]
        self.assertEqual(list(_banks(whole, (10, 7))), [])

    @skipUnless((FONT_DIR / "Arial Bold.ttf").is_file(), "macOS atlas typefaces")
    def test_print_caption_follows_map_on_overview_and_facing_pages(self):
        for slug, pages, edition, need in (("reed-fen", 1, "field", "water"),
                                          ("fox-reach", 3, "classic", "woodland"),
                                          ("basalt-cut", 2, "transit", "large_type"),
                                          ("pine-inlet", 2, "alpine", "monochrome")):
            with self.subTest(edition=edition), TemporaryDirectory() as tmp:
                spec, = drafts(propose(dict(geography={"source": slug}, audience="Visitors",
                                            purpose="Trace the route and identify stops.",
                                            imprint="neutral", composition="folio", edition=edition,
                                            page_budget=pages, needs=["paper", need])))
                atlas = plan_for(spec, json.loads(read(slug, ROOT)))
                render_atlas(spec, atlas, Path(tmp), repair={"placement": "leaders"})
                document = PdfReader(Path(tmp, "atlas.pdf"))
                self.assertEqual(len(document.pages), pages)
                for n, page in enumerate(document.pages, 1):
                    baselines = {}

                    def collect(text, matrix, position, font, size):
                        if text.strip():
                            baselines[text.strip()] = float(page.mediabox.height) - position[5]

                    page.extract_text(visitor_text=collect)
                    bottom = 56 + atlas["pages"][n-1]["frame_pt"][1]
                    self.assertEqual(baselines[spec["title"]], bottom+36)
                    self.assertEqual(baselines["Trail"], bottom+23)
                    self.assertEqual(baselines["Woodland"], bottom+71)
                    self.assertEqual(baselines["Grid north up"], 46)
                    if pages > 1:
                        self.assertEqual(baselines[f"Sheet {n:02} of {pages:02}"], 46)
