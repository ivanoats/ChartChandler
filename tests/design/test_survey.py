"""Geographic checks before sending independently prepared sheets to either painter."""
import json
import math
from unittest import TestCase
from unittest.mock import patch

from pyproj import Transformer
from shapely import Polygon

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import PLANNED_CATALOG, inventory, read
from chart_chandler.design import survey


class SurveyTests(TestCase):
    def test_transverse_mercator_perimeter_and_equator(self):
        for west, zone in [(-180, 1), (-12, 29), (0, 31), (174, 60)]:
            for south, north, base in [(-79.99, 0, 32700), (0, 83.99, 32600)]:
                points = [(west+x, y) for x in (0, 1, 3, 5, 6) for y in (south, (south+north)/2, north)]
                bounds = dict(id="bounds", properties={}, geometry=dict(type="MultiPoint", coordinates=points))
                with patch.object(Transformer, "from_crs", side_effect=AssertionError("shared projection")):
                    crs, features = survey.project({"features": [bounds]}, [west, south, west+6, north])
                self.assertEqual(crs, f"EPSG:{base+zone}")
                control = Transformer.from_crs(4326, crs, always_xy=True)
                for point, result in zip(points, features[0]["coordinates"], strict=True):
                    self.assertLess(math.dist(control.transform(*point), result), 1e-6)

    def test_domain_rejections(self):
        for extent in ([5, 0, 7, 1], [0, 0, 6, 84], [-6, -80, 0, 0], [0, -1, 1, 1]):
            with self.assertRaises(ValueError):
                survey.project({"features": []}, extent)
        stop = dict(id="a", properties={}, geometry=dict(type="Point", coordinates=(2, 2)))
        with self.assertRaises(ValueError):
            survey.project({"features": [stop]}, [0, 0, 1, 1])
        for budget, scales in ((True, [20000]), (7, [20000]), (1, [22000]), (1, [20000])):
            with self.assertRaises(ValueError):
                survey.sheets([(0, 0), (3000, 0)], {}, frame_in=(4.75, 6.5), scales=scales, max_pages=budget)
        with self.assertRaises(ValueError):
            survey.sheets([(0, 0), (500, 0)], {"lost": (0, 5000)}, frame_in=(4.75, 6.5),
                          scales=[20000], max_pages=1)

    def test_projections_and_seams_across_all_public_sources(self):
        control = Transformer.from_crs(4326, 32626, always_xy=True)
        for slug in PLANNED_CATALOG:
            with self.subTest(slug=slug):
                data = json.loads(read(slug, ROOT))
                crs, features = survey.project(data, inventory(data)[1])
                self.assertEqual(crs, "EPSG:32626")
                for feature, item in zip(data["features"], features, strict=True):
                    shape = feature["geometry"]
                    original, projected = shape["coordinates"], item["coordinates"]
                    if shape["type"] == "Point":
                        original, projected = [original], [projected]
                    if shape["type"] == "Polygon":
                        original, = original
                    for a, b in zip(original, projected, strict=True):
                        self.assertLess(math.dist(control.transform(*a), b), 1e-6)
                route, = (f["coordinates"] for f in features if f["kind"] == "route")
                stops = {f["id"]: f["coordinates"] for f in features if f["kind"] == "stop"}
                pages = survey.sheets(route, stops, frame_in=(4.75, 6.5), scales=(20000, 25000, 30000, 40000),
                                      max_pages=6)
                self.assertEqual(set(stops), {s for p in pages for s in p["stops"]})
                for a, b in zip(pages, pages[1:]):
                    left, _, right, _ = a["extent"]
                    self.assertAlmostEqual(right - b["extent"][0], .2*(right-left))
                for page in pages:
                    plate = survey.prepare(features, dict(page, frame_pt=[342, 468]), True)
                    self.assertEqual([s["id"] for s in plate["stops"]], page["stops"])
                    for kind, coords in plate["paths"]:
                        self.assertTrue(all(-1e-8 <= x <= 342+1e-8 and -1e-8 <= y <= 468+1e-8 for x, y in coords))
                        if kind in ("water", "woodland"):
                            self.assertTrue(Polygon(coords).is_valid)

    def test_clipped_paths_keep_chainage_and_disconnected_parts(self):
        # Ten points square at a scale where each point is 12.7 metres.
        page = dict(frame_pt=(10, 10), scale=36000, extent=[0, 0, 127, 127], stops=["start", "end"])

        def shape(kind, points):
            return dict(kind=kind, coordinates=[(12.7*x, 12.7*y) for x, y in points])

        route = shape("route", [(1, 2), (12, 2), (12, 8), (9, 8)])
        contour = shape("contour", [(-5, 6), (-5, 4), (20, 4)])
        water = shape("water", [(1, 3), (3, 3), (3, 11), (7, 11), (7, 3), (9, 3), (9, 13), (1, 13), (1, 3)])
        features = [route, contour, water] + [
            dict(kind="stop", id=key, name=key.title(), coordinates=route["coordinates"][index])
            for index, key in [(0, "start"), (-1, "end")]]
        plate = survey.prepare(features, page, False)
        self.assertEqual([k for k, _ in plate["paths"]], ["contour", "water", "water", "route", "route"])
        self.assertEqual([s["km"] for s in plate["stops"]], [0, .25])
        self.assertAlmostEqual(plate["trail_phase"][plate["paths"][-1][1][0]], 19 % 4.5)
        self.assertAlmostEqual(next(iter(plate["contour_phase"].values())), 7 % 4.5)
        self.assertAlmostEqual(sum(Polygon(p).area for k, p in plate["paths"] if k == "water"), 28)
        with self.assertRaises(ValueError):
            survey.prepare(features, dict(page, scale=20000), False)
