"""Adversarial checks against source controls, independent of the guide renderer."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from PIL import Image
from shapely.geometry import LineString

from chart_chandler.contracts import ROOT
from chart_chandler.evaluate import guide, pdf as proof


class GuideTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name)
        with ZipFile(ROOT / "fixtures/larchwater.zip") as archive:
            for name in ("larchwater.gpkg", "elevation.tif"):
                (self.base / name).write_bytes(archive.read(name))

    def test_missing_candidate_never_accepted(self):
        spec = json.loads((ROOT / "examples/larchwater-print.json").read_bytes())
        report = guide.inspect_guide(spec, self.base, self.base)
        self.assertFalse(report["accepted"])
        checks = {row["id"]: row["verdict"] for row in report["checks"]}
        self.assertEqual(set(spec["acceptance_checks"]), checks.keys())
        self.assertEqual("unverified", checks["VIS-01"])
        self.assertEqual("unverified", checks["RUN-01"])
        self.assertEqual("fail", checks["GEO-03"])
        self.assertEqual("fail", checks["DEL-01"])

    def test_displaced_seam(self):
        # The two center columns sample the route on opposite sides of the join.
        for name, x, y in [("west", 1439, 1258), ("east", 0, 1256)]:
            image = Image.new("RGB", (1440, 2040), "white")
            image.paste("#ce4227", (x, y - 12, x + 1, y + 12))
            image.save(self.base / f"{name}.png")
        guide.seam(self.base, self.base)
        image.paste("white", (0, 0, 1, 2040))
        image.paste("#ce4227", (0, 1200, 1, 1224))
        image.save(self.base / "east.png")
        with self.assertRaisesRegex(ValueError, "Seam displacement"):
            guide.seam(self.base, self.base)

    def test_wrong_elevation_or_stop(self):
        line = guide.route(self.base)
        self.assertAlmostEqual(line.length, 13431.82966, places=4)
        start = dict(name="Alderford", x=3540, y=3550, distance_m=0, elevation_m=810)
        example = dict(length_m=13431.83, stops=[start])
        with Image.open(self.base / "elevation.tif") as dem:
            with self.assertRaisesRegex(ValueError, "DEM mismatch"):
                guide.profile(example, line, dem)
            start["elevation_m"] = 488.47
            start["x"] += 10
            with self.assertRaisesRegex(ValueError, "Position error"):
                guide.profile(example, line, dem)

    def test_missing_or_shifted_route_ink(self):
        line = LineString([(10, 60), (350, 60)])
        image = Image.new("RGB", (360, 120), "white")
        image.paste("#ce4227", (0, 55, 360, 66))
        self.assertGreater(guide.trail_pixels(image, [0, 0, 360, 120], line), 0)
        image.paste("white", (120, 55, 140, 66))
        with self.assertRaisesRegex(ValueError, "Trail missing"):
            guide.trail_pixels(image, [0, 0, 360, 120], line)

    def test_wrong_scale_bar(self):
        from chart_chandler import pdf_fixtures

        with pdf_fixtures.open() as pdf:
            page = pdf.new_page()
            page.insert_text((100, 570), "2 km")
            page.draw_line((132, 584.5), (273.732, 584.5))
            for x in (132, 202.866, 273.732):
                page.draw_line((x, 581.5), (x, 587.5))
            with proof.open(stream=pdf.tobytes()) as doc:
                guide.scale_bar(doc[0], 132)
            wrong = pdf.new_page()
            wrong.insert_text((100, 570), "2 km")
            wrong.draw_line((132, 584.5), (132.142, 584.5))
            with proof.open(stream=pdf.tobytes()) as doc, self.assertRaisesRegex(ValueError, "mis-scaled"):
                guide.scale_bar(doc[1], 132)
