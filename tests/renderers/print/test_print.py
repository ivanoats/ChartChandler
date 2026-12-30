"""Producer integration tests. Independent acceptance remains with A6."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image
from chart_chandler.evaluate import pdf as inspector

from chart_chandler.renderers.print import render


class PrintTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[3]
        self.spec = json.loads((root / "examples/synthetic-print.json").read_bytes())
        self.geometry = json.loads((root / "fixtures/synthetic-geometry.json").read_bytes())
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.output = Path(work.name) / "artifacts"
        self.output.mkdir()

    def test_reject_unsupported_input_before_qgis(self):
        self.spec["title"] = "[% user_account_name %]"
        with self.assertRaises(ValueError):
            render(self.spec, self.geometry, self.output)
        self.spec["title"] = "Synthetic river test"
        self.geometry["route"][0][0] += 5
        with self.assertRaises(ValueError):
            render(self.spec, self.geometry, self.output)

    def test_existing_output_is_preserved(self):
        marker = self.output / "map.pdf"
        marker.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            render(self.spec, self.geometry, self.output)
        self.assertEqual(marker.read_bytes(), b"existing")

    @unittest.skipUnless(os.getenv("CHART_CHANDLER_NATIVE") == "1", "opt in to native QGIS")
    def test_repeat_and_cancel(self):
        results = []
        for attempt in ("first", "second"):
            dest = self.output / attempt
            dest.mkdir()
            versions = render(self.spec, self.geometry, dest)
            self.assertEqual(versions["qgis"], "4.4.1-Auckland")
            evidence = []
            for sheet in (dest, dest / "left", dest / "right"):
                with Image.open(sheet / "map.png") as png:
                    self.assertEqual(png.size, (1875, 2775))
                    self.assertAlmostEqual(png.info["dpi"][0], 300, places=2)
                    evidence.append(hashlib.sha256(png.tobytes()).digest())
                with inspector.open(sheet / "map.pdf") as pdf:
                    page = pdf[0]
                    self.assertEqual(tuple(page.trimbox), (9, 9, 441, 657))
                    self.assertEqual(tuple(page.bleedbox), (0, 0, 450, 666))
                    self.assertIn("Synthetic test data", page.get_text())
                    self.assertTrue(page.get_fonts())
                    for font in page.get_fonts():
                        self.assertTrue(pdf.extract_font(font[0])[3])
                    evidence.append(hashlib.sha256(page.get_pixmap(dpi=150).samples).digest())
                with ZipFile(sheet / "map.qgz") as project:
                    xml = project.read("map.qgs")
                    for layer in (b"route", b"points"):
                        self.assertIn(b"./map.gpkg|layername=" + layer, xml)
                    self.assertNotIn(b"/Users/", xml)
                self.assertTrue((sheet / "map.gpkg").is_file())
            results.append(evidence)
        self.assertEqual(*results)

        calls = []

        def stop_second(proc):
            calls.append(proc)
            if len(calls) == 2:
                raise InterruptedError()
            return proc.wait(timeout=120)

        dest = self.output / "cancelled"
        dest.mkdir()
        with self.assertRaises(InterruptedError):
            render(self.spec, self.geometry, dest, wait_process=stop_second)
        self.assertIsNotNone(calls[-1].poll())
        self.assertFalse(list(dest.iterdir()))
