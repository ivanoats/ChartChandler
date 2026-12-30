"""Cartographic producer tests. Independent proof inspection belongs to A6."""
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import box, MultiLineString

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import draft, read
from chart_chandler.design.atlas import layout
from chart_chandler.renderers.atlas import Font, FONT_DIR, Plate, render_atlas


def example(slug, medium):
    spec = draft(slug, medium)
    return spec, layout(json.loads(read(slug, ROOT)), spec["geography"]["extent"])


@unittest.skipUnless((FONT_DIR/"Arial Bold.ttf").is_file(), "macOS atlas typefaces")
class AtlasTests(unittest.TestCase):
    def test_repair_retains_geometry_and_every_label(self):
        font = Font(fontfile=str(FONT_DIR/"Arial Bold.ttf"))
        for slug, strategy in (("copper-vale", "leaders"), ("juniper-wash", "alternates")):
            _, atlas = example(slug, "print")
            original = deepcopy(atlas)
            changed = False
            for page in atlas["pages"]:
                before = Plate(atlas["features"], page, font, "preferred")
                after = Plate(atlas["features"], page, font, strategy)
                changed |= before.labels != after.labels
                self.assertEqual(before.paths, after.paths)
                self.assertEqual(before.stops, after.stops)
                self.assertEqual(set(after.labels), set(page["stops"]))
                for a, b in combinations(after.labels.values(), 2):
                    self.assertFalse(a.conflicts(b))
            self.assertTrue(changed)
            self.assertEqual(original, atlas)

    def test_keeps_trail_and_road_crossings_visible(self):
        font = Font(fontfile=str(FONT_DIR/"Arial Bold.ttf"))
        for slug, strategy in (("copper-vale", "leaders"), ("juniper-wash", "alternates")):
            _, atlas = example(slug, "print")
            for page in atlas["pages"]:
                for placement in ("preferred", strategy):
                    plate = Plate(atlas["features"], page, font, placement)
                    for kind in ("road", "route"):
                        paths = MultiLineString([p for k, p in plate.paths if k == kind])
                        for label in plate.labels.values():
                            self.assertFalse(paths.intersects(box(*label.bounds)), (slug, kind, label))

    def test_clean_sheet_stays_pixel_identical(self):
        spec, atlas = example("copper-vale", "print")
        with TemporaryDirectory() as tmp:
            base, revised = Path(tmp)/"base", Path(tmp)/"revised"
            base.mkdir()
            revised.mkdir()
            render_atlas(spec, atlas, base)
            render_atlas(spec, atlas, revised, repair={"placement":"leaders"})
            def pixels(folder, index):
                return (folder/f"page-{index:02}.png").read_bytes()
            self.assertNotEqual(pixels(base, 1), pixels(revised, 1))
            self.assertEqual(pixels(base, 2), pixels(revised, 2))

    def test_repair_rejects_extra_instructions(self):
        spec, atlas = example("juniper-wash", "web")
        with TemporaryDirectory() as tmp:
            for repair in ({"placement":"drop"}, {"placement":"leaders", "skip":["stop-1"]}):
                with self.assertRaises(ValueError):
                    render_atlas(spec, atlas, Path(tmp), repair=repair)
            self.assertFalse(list(Path(tmp).iterdir()))
