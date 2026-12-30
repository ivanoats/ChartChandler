"""Geographic and contract tests for local atlas plans before any render."""
import json
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from chart_chandler.contracts import ROOT, semantics, validate
from chart_chandler.data.atlas import PROFILES, atlas_snapshot, draft, inventory
from chart_chandler.design import plan
from chart_chandler.design.atlas import layout, project, sheets


class AtlasPlanTests(unittest.TestCase):
    def test_each_treatment_shares_geography_and_fits_frames(self):
        for slug, count in (("copper-vale", 2), ("juniper-wash", 3)):
            baseline = None
            for medium in ("web", "print"):
                for profile in PROFILES:
                    spec = draft(slug, medium, profile)
                    semantics(spec)
                    self.assertEqual(spec["status"], "draft")
                    self.assertLess(len(json.dumps(spec, indent=2).encode()), 65536)
                    sources, raw = atlas_snapshot(spec, ROOT)
                    intent = validate("design-plan", plan(spec, sources))
                    self.assertEqual(intent["hierarchy"][0], "route")
                    self.assertEqual(intent["palette"], PROFILES[profile])
                    result = layout(json.loads(raw), sources["extent"])
                    if baseline is None:
                        baseline = result
                    self.assertEqual(result, baseline)
            self.assertEqual(baseline["crs"], "EPSG:32626")
            pages = baseline["pages"]
            self.assertEqual(len(pages), count)
            stops = {s["id"] for s in baseline["features"] if s["kind"] == "stop"}
            self.assertEqual(stops, {key for p in pages for key in p["stops"]})
            for a, b in zip(pages, pages[1:]):
                w = a["extent"][2] - a["extent"][0]
                self.assertAlmostEqual(a["extent"][2]-b["extent"][0], .2*w)
                self.assertAlmostEqual(w, 4.75*.0254*a["scale"])

    def test_policy_rejects_modified_drafts_and_sources(self):
        spec = draft("juniper-wash", "web")
        for field, key, val in [("geography","crs","EPSG:3857"),
                                ("style","palette",{}), ("limits","max_cost_usd",1),
                                ("limits","max_repairs_per_stage",3)]:
            edited = deepcopy(spec)
            edited[field][key] = val
            with self.assertRaises(ValueError):
                atlas_snapshot(edited, ROOT)
        with self.assertRaises(ValueError):
            draft("../../other", "web")
        with tempfile.TemporaryDirectory() as folder:
            fixtures = Path(folder)/"fixtures"
            fixtures.mkdir()
            (fixtures/"juniper-wash.geojson").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "digest"):
                atlas_snapshot(spec, Path(folder))
            (fixtures/"copper-vale.geojson").symlink_to(ROOT/"fixtures/copper-vale.geojson")
            with self.assertRaisesRegex(ValueError, "safely"):
                draft("copper-vale", "web", root=Path(folder))

    def test_detached_stop_or_duplicate_id(self):
        original = json.loads((ROOT/"fixtures/copper-vale.geojson").read_bytes())
        for mutation in ("duplicate", "detached"):
            case = deepcopy(original)
            if mutation == "duplicate":
                case["features"].append(case["features"][2])
            else:
                case["features"][-2]["geometry"]["coordinates"] = [0,0]
            with self.assertRaises(ValueError):
                inventory(case)

    def test_adapts_scale_and_rejects_incompatible_areas(self):
        self.assertEqual(len(sheets([(0,0),(300,300)], {})), 1)
        self.assertGreater(sheets([(0,0),(2000,4200)], {})[0]["scale"], 20000)
        with self.assertRaises(ValueError):
            sheets([(0,0),(50000,0)], {})
        self.assertEqual(project({"features":[]}, [9,-10,10,-9])[0], "EPSG:32732")
        for extent in ([5,3,7,4], [-27,-1,-26,1], [0,84,1,85]):
            with self.assertRaises(ValueError):
                project({"features":[]}, extent)
