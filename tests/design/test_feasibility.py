"""Geographic coverage for planning a brief with no registered reading task."""
import json
import unittest

from pyproj import Transformer

from chart_chandler.contracts import ROOT
from chart_chandler.design.feasibility import enumerate_layouts


class FeasibilityTests(unittest.TestCase):
    def test_pinned_routes_enumerate_every_fit_and_retain_stops(self):
        scales = [20000, 25000, 30000, 40000, 50000]
        for source, counts, overview in (
            ("copper-vale", [2, 2, 2, 1, 1], 25000),
            ("juniper-wash", [3, 3, 2, 2, 2], 40000),
        ):
            features = json.loads((ROOT / "fixtures" / f"{source}.geojson").read_bytes())["features"]
            expected = {f["id"] for f in features if f["properties"]["kind"] == "stop"}
            result = enumerate_layouts({"source": source})
            self.assertEqual(result["crs"], "EPSG:32626")
            plans = result["candidates"]
            self.assertEqual([(p["scale"], p["page_count"]) for p in plans if p["family"] == "series"],
                             list(zip(scales, counts)))
            self.assertEqual([(p["scale"], p["page_count"]) for p in plans if p["family"] == "overview"],
                             [(n, 1) for n in scales if n >= overview])
            for plan in plans:
                self.assertEqual({s for page in plan["pages"] for s in page["stops"]}, expected)
                self.assertEqual(len(plan["pages"]), plan["page_count"])
                for page in plan["pages"]:
                    self.assertEqual(page["scale"], plan["scale"])
                    x, y, right, top = page["extent"]
                    w, h = plan["frame_pt"]
                    self.assertAlmostEqual(right - x, w / 72 * .0254 * plan["scale"])
                    self.assertAlmostEqual(top - y, h / 72 * .0254 * plan["scale"])

    def test_projected_parallel_turns_inside_box_in_both_hemispheres(self):
        # The largest frame admits 6934.2 m vertically after margins. At
        # 69.062°, corners alone span 6917 m but the full box spans 6945 m.
        for sign, crs in ((1, "EPSG:32632"), (-1, "EPSG:32732")):
            def box(edge):
                south, north = sorted((sign * 69, sign * edge))
                return {"bbox": [8.71, south, 9.31, north]}

            self.assertEqual(enumerate_layouts(box(69.062))["candidates"], [])
            good = box(69.0619)
            result = enumerate_layouts(good)
            self.assertEqual(result["crs"], crs)
            plan, = result["candidates"]
            self.assertEqual((plan["family"], plan["page_count"], plan["scale"]), ("series", 5, 50000))
            transform = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
            safe = []
            for page in plan["pages"]:
                self.assertEqual(page["stops"], [])
                x, y, right, top = page["extent"]
                dx, dy = .08 * (right - x), .08 * (top - y)
                safe.append((x + dx, y + dy, right - dx, top - dy))
            for lat in good["bbox"][1::2]:
                for i in range(601):
                    x, y = transform.transform(8.71 + i / 1000, lat)
                    self.assertTrue(any(a <= x <= c and b <= y <= d for a, b, c, d in safe))

    def test_sheet_ceiling_includes_overlap_and_safe_edges(self):
        plan, = enumerate_layouts({"bbox": [8.64, 69, 9.36, 69.001]})["candidates"]
        self.assertEqual((plan["scale"], plan["page_count"]), (50000, 6))
        for a, b in zip(plan["pages"], plan["pages"][1:]):
            width = a["extent"][2] - a["extent"][0]
            self.assertAlmostEqual(a["extent"][2] - b["extent"][0], width * .2)
        self.assertEqual(enumerate_layouts({"bbox": [8.62, 69, 9.38, 69.001]})["candidates"], [])

    def test_small_box_is_detached_and_requires_no_stops(self):
        area = {"bbox": [-180, 0, -179.99, .01]}
        result = enumerate_layouts(area)
        self.assertEqual(result["crs"], "EPSG:32601")
        self.assertEqual(len(result["candidates"]), 10)
        self.assertTrue(all(p["page_count"] == 1 for p in result["candidates"]))
        result["extent"][0] = 0
        result["candidates"][0]["frame_pt"].clear()
        self.assertEqual(area["bbox"][0], -180)
        self.assertEqual(enumerate_layouts(area)["candidates"][0]["frame_pt"], [342, 468])

    def test_invalid_request_is_distinct_from_no_fit(self):
        self.assertEqual(enumerate_layouts({"bbox": [8, 21, 11, 22]})["candidates"], [])
        invalid = [None, [], {}, {"source": []}, {"source": "../copper-vale"},
                   {"source": "juniper-wash", "bbox": [8, 21, 11, 22]}, {"bbox": [], "crs": "EPSG:3857"}]
        for bbox in (None, "abcd", [], [1, 2, 3], [1, 2, 1, 4], [3, 2, 1, 4], [5, 3, 7, 4],
                     [179, 33, -179, 34], [9, -2, 11, 2], [9, -80, 11, -79], [9, 83, 11, 84]):
            invalid.append({"bbox": bbox})
        for bad in (True, "1", [], None, float("nan"), float("inf"), -(10**500)):
            invalid.append({"bbox": [bad, 2, 3, 4]})
        for case in invalid:
            with self.subTest(case=case), self.assertRaises(ValueError):
                enumerate_layouts(case)
