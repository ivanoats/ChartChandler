"""Producer regressions for the expanded atlas renderer. A6 inspects delivered marks."""
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chart_chandler.evaluate import pdf
from shapely.geometry import MultiLineString, box

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.briefs import CASES, draft, plan_for
from chart_chandler.renderers.atlas import Font, FONT_DIR, Plate, render_atlas


def prepare(name):
    spec = draft(name, "print")
    return spec, plan_for(spec, json.loads(read(CASES[name]["source"], ROOT)))


@unittest.skipUnless((FONT_DIR/"Arial Bold.ttf").is_file(), "macOS atlas typefaces")
class BriefLayoutTests(unittest.TestCase):
    def test_every_name_fits_and_clears_trail_roads_and_stops(self):
        font = Font(fontfile=str(FONT_DIR/"Arial Bold.ttf"))
        for name in CASES:
            _, atlas = prepare(name)
            for index, page in enumerate(atlas["pages"], 1):
                with self.subTest(name=name, page=index):
                    plate = Plate(atlas["features"], page, font, "leaders")
                    frame = box(0, 0, *page["frame_pt"])
                    paths = MultiLineString([p for k, p in plate.paths if k in ("road", "route")])
                    self.assertEqual(set(plate.labels), set(page["stops"]))
                    for a, b in combinations(plate.labels.values(), 2):
                        self.assertFalse(a.conflicts(b))
                    for label in plate.labels.values():
                        backing = box(*label.bounds)
                        self.assertTrue(frame.contains(backing))
                        self.assertFalse(paths.intersects(backing))
                        for stop in plate.stops:
                            x, y = stop["point"]
                            self.assertFalse(backing.intersects(box(x-4, y-4, x+4, y+4)))

    def test_landscape_overview_matches_print_and_web(self):
        for name in ("copper-vale-woodland", "juniper-wash-reproduction"):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                spec, atlas = prepare(name)
                folder = Path(tmp)
                render_atlas(spec, atlas, folder)
                with pdf.open(folder / "atlas.pdf") as doc:
                    self.assertEqual(len(doc), 1)
                    self.assertEqual(tuple(doc[0].rect), (0, 0, 666, 540))
                    self.assertEqual(tuple(doc[0].trimbox), (9, 9, 657, 531))
                    text = " ".join(doc[0].get_text().split())
                    self.assertIn(f'1:{CASES[name]["scale"]:,}', text)
                    self.assertIn("ROUTE OVERVIEW", text)
                render_atlas(draft(name, "web"), atlas, folder)
                html = (folder / "index.html").read_text()
                self.assertIn('viewBox="0 0 540 342"', html)
                self.assertIn('Route overview', html)
                self.assertIn('cx=270,cy=171', html)
                self.assertNotRegex(html, r"__[A-Z]+__")

    def test_wrong_family_or_scale_rejected_before_output(self):
        with TemporaryDirectory() as tmp:
            spec, atlas = prepare("copper-vale-woodland")
            for case in ("series", "unknown"):
                with self.assertRaises(ValueError):
                    render_atlas(spec, dict(atlas, family=case), Path(tmp))
            atlas["pages"][0]["scale"] = 30000
            with self.assertRaises(ValueError):
                render_atlas(spec, atlas, Path(tmp))
            self.assertFalse(list(Path(tmp).iterdir()))
