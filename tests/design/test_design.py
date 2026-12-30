from copy import deepcopy
import json
from pathlib import Path
import unittest

from chart_chandler.design import plan

ROOT = Path(__file__).resolve().parents[2]


class DesignTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((ROOT / "examples/synthetic-print.json").read_text())
        self.manifest = {
            "version": "0.1", "source": deepcopy(self.spec["sources"][0]), "crs": "LOCAL_TEST_METRES",
            "extent": [0, 0, 1000, 1000], "features": ["route", "route-start", "route-end"],
        }

    def test_hierarchy_retains_optional_layers_when_available(self):
        route = self.spec["layers"][0]
        self.spec["layers"] = [
            dict(route, id="land", role="context", required=False),
            dict(route, id="town", role="reference", required=False),
            dict(route, id="path", role="reference"),
            route,
        ]
        self.manifest["features"].extend(["land", "path"])
        result = plan(self.spec, self.manifest)
        self.assertEqual(result["hierarchy"], ["route", "path", "land"])
        self.assertEqual(len(result["omissions"]), 1)
        self.assertIn("town", result["omissions"][0])
        self.assertIn("every", result["generalization"])

    def test_preserve_palette_and_geography(self):
        original = deepcopy(self.spec)
        result = plan(self.spec, self.manifest)
        self.assertIn("0.75 in", result["layout"])
        self.assertIn("left", result["layout"])
        self.assertTrue(any("shape" in text for text in result["principles"]))
        self.assertEqual(result["palette"], self.spec["style"]["palette"])
        result["palette"].clear()
        self.assertEqual(self.spec, original)

    def test_conflicts_block_design(self):
        for patch in [
            {"features": ["route", "route-start"]}, {"features": ["route-end"]},
            {"source": dict(self.manifest["source"], sha256="0" * 64)},
            {"extent": [0, 0, 500, 1000]}, {"crs": "EPSG:4326"},
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                plan(self.spec, self.manifest | patch)

    def test_print_requires_safe_area(self):
        self.spec["print"]["binding_safe_in"] = 8
        with self.assertRaises(ValueError):
            plan(self.spec, self.manifest)

    def test_sibling_presentation(self):
        # Compare design intent only. The planar web fixture cannot be rendered.
        web = json.loads((ROOT / "examples/synthetic-web.json").read_text())
        static = plan(self.spec, self.manifest)
        interactive = plan(web, self.manifest)
        for key in ("hierarchy", "generalization", "omissions", "palette", "profile"):
            self.assertEqual(static[key], interactive[key])
        self.assertIn("keyboard", interactive["layout"])
        self.assertIn("variable scale", interactive["layout"])
        self.assertNotEqual(static["layout"], interactive["layout"])
