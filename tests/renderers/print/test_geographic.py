"""Producer regression checks for the sibling WGS84 print fixture."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from chart_chandler.evaluate import pdf as inspector
from PIL import Image, ImageChops

from chart_chandler.renderers.print import render, render_geographic


class GeographicPrintTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[3]
        self.spec = json.loads((root / "examples/fictional-print.json").read_bytes())
        self.geometry = json.loads((root / "fixtures/fictional.geojson").read_bytes())
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.output = Path(work.name)

    def test_fixture_cannot_switch_coordinate_systems(self):
        with self.assertRaises(ValueError):
            render(self.spec, self.geometry, self.output)
        self.geometry["features"][0]["geometry"]["coordinates"][0].reverse()
        with self.assertRaises(ValueError):
            render_geographic(self.spec, self.geometry, self.output)
        self.assertFalse(list(self.output.iterdir()))

    @unittest.skipUnless(os.getenv("CHART_CHANDLER_NATIVE") == "1", "opt in to native QGIS")
    def test_projected_bundle(self):
        first, second = self.output / "first", self.output / "second"
        for dest in (first, second):
            dest.mkdir()
            render_geographic(self.spec, self.geometry, dest)
        for sheet in (".", "left", "right"):
            directory = first / sheet
            with sqlite3.connect(directory / "map.gpkg") as db:
                self.addCleanup(db.close)
                layers = db.execute("SELECT table_name, srs_id FROM gpkg_geometry_columns").fetchall()
                self.assertEqual(dict(layers), {"route": 3395, "points": 3395})
            with inspector.open(directory / "map.pdf") as pdf:
                text = pdf[0].get_text()
                self.assertIn("Meridian Reach", text)
                self.assertIn("1:12500", text)
                self.assertIn("World Mercator", text)
                self.assertEqual("Start" in text, sheet != "right")
                self.assertEqual("End" in text, sheet != "left")
            with Image.open(directory / "map.png") as a, Image.open(second / sheet / "map.png") as b:
                self.assertIsNone(ImageChops.difference(a, b).getbbox(alpha_only=False))
