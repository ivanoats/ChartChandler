"""Production fixture reproducibility and diversity, independent of the task roster."""
from collections import Counter
from itertools import combinations
import json
import unittest

from shapely.affinity import translate
from shapely.geometry import LineString, Polygon, box

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import inventory
from chart_chandler.design.atlas import layout
from scripts.pilot_geographies import encode, practice_samples, samples


class PilotGeographyTests(unittest.TestCase):
    def test_generate_pinned_data_within_reader_limit(self):
        collections = dict(samples())
        self.assertEqual(len(collections), 12)
        practice = dict(practice_samples())
        self.assertEqual(len(practice), 4)
        self.assertTrue(practice.keys().isdisjoint(collections))
        for slug, data in (collections | practice).items():
            with self.subTest(source=slug):
                raw = encode(data)
                self.assertLess(len(raw), 512 * 1024)
                self.assertEqual(raw, (ROOT / "fixtures" / (slug + ".geojson")).read_bytes())

    def test_separate_landscapes_and_names_across_the_atlas(self):
        names, bounds, routes, networks, sheets = set(), [], [], set(), Counter()
        for slug in ("juniper-wash", "copper-vale"):
            data = json.loads((ROOT / "fixtures" / (slug + ".geojson")).read_bytes())
            names.update(f["properties"]["name"] for f in data["features"]
                         if f["properties"]["kind"] == "stop")
            bounds.append(box(*inventory(data)[1]))

        for slug, data in (*samples(), *practice_samples()):
            with self.subTest(source=slug):
                _, extent = inventory(data)
                region = box(*extent)
                self.assertTrue(all(region.disjoint(previous) for previous in bounds))
                bounds.append(region)
                design = layout(data, extent)
                self.assertEqual(design["crs"], "EPSG:32626")
                self.assertTrue(all(p["scale"] == 20000 for p in design["pages"]))
                sheets[len(design["pages"])] += 1
                features = design["features"]
                stops = [f["name"] for f in features if f["kind"] == "stop"]
                self.assertGreaterEqual(len(stops), 7)
                self.assertEqual(len(stops), len(set(stops)))
                self.assertTrue(names.isdisjoint(stops))
                names.update(stops)
                counts = Counter(f["kind"] for f in features)
                networks.add((counts["road"], counts["stream"], counts["woodland"], counts["contour"]))
                route, = [LineString(f["coordinates"]) for f in features if f["kind"] == "route"]
                water, = [Polygon(f["coordinates"]) for f in features if f["kind"] == "water"]
                self.assertTrue(route.disjoint(water))
                routes.append(translate(route, xoff=-route.bounds[0], yoff=-route.bounds[1]))

        self.assertEqual(sheets, {2: 9, 3: 7})
        self.assertEqual(len(networks), 16)
        # Remove translations before comparing the trail silhouettes in metres.
        for first, second in combinations(routes, 2):
            self.assertGreater(first.hausdorff_distance(second), 200)
