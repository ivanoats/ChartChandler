"""A3 and A2 draft policy, scale selection and continuity before rendering."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from chart_chandler.contracts import canonical
from chart_chandler.data import snapshot
from chart_chandler.data.atlas import draft as legacy_draft
from chart_chandler.design import plan, registry
from chart_chandler.design.atlas import layout, sheets
from chart_chandler.design.briefs import CASES, case_id, draft, plan_for


class ReadingTaskTests(unittest.TestCase):
    def test_paired_trials_share_scale_frame_and_complete_stop_coverage(self):
        expected = {
            "copper-vale-crossings": (20000, 2), "copper-vale-woodland": (25000, 1),
            "copper-vale-reproduction": (25000, 2), "juniper-wash-crossings": (30000, 2),
            "juniper-wash-woodland": (20000, 3), "juniper-wash-reproduction": (40000, 1),
        }
        self.assertEqual(CASES.keys(), expected.keys())
        for key, (scale, count) in expected.items():
            with self.subTest(key=key):
                printed, web = draft(key, "print"), draft(key, "web")
                self.assertEqual(case_id(printed), key)
                self.assertEqual(case_id(web), key)
                self.assertEqual(printed["status"], "draft")
                self.assertEqual(printed["purpose"], web["purpose"])
                self.assertIn(f"1:{scale:,}", web["medium_rationale"])
                self.assertIn("variable zoom", web["medium_rationale"])
                src, raw = snapshot(printed)
                self.assertEqual((src, raw), snapshot(web))
                intent = plan(printed, src)
                self.assertEqual(intent["hierarchy"][0], "route")
                self.assertFalse(intent["omissions"])
                self.assertEqual(len(intent["hierarchy"]), len(src["features"]))
                data = json.loads(raw)
                chart = plan_for(printed, data)
                self.assertEqual(chart, plan_for(web, data))
                self.assertEqual(chart["features"], layout(data, src["extent"])["features"])
                self.assertEqual(chart["family"], "overview" if count == 1 else "series")
                self.assertEqual(len(chart["pages"]), count)
                self.assertEqual({f["id"] for f in chart["features"] if f["kind"] == "stop"},
                                 {k for page in chart["pages"] for k in page["stops"]})
                trim = printed["print"]
                self.assertEqual((trim["trim_width_in"], trim["trim_height_in"]),
                                 (9, 7.25) if count == 1 else (6, 9))
                for page in chart["pages"]:
                    self.assertEqual(page["frame_pt"], [540, 342] if count == 1 else [342, 468])
                    self.assertEqual(page["scale"], scale)
                    x0, y0, x1, y1 = page["extent"]
                    for length, pt in zip([x1-x0, y1-y0], page["frame_pt"]):
                        self.assertAlmostEqual(length, pt / 72 * .0254 * scale)

    def test_trial_profiles_match_registered_reading_preferences(self):
        for brief in registry.briefs():
            spec = draft(brief["id"], "print")
            self.assertEqual(spec["style"]["profile_id"], registry.explore(brief)["selected"])
            self.assertEqual((spec["purpose"], spec["audience"]), (brief["purpose"], brief["audience"]))
            self.assertLess(len(canonical(spec)), 65536)

    def test_registered_draft_rejects_task_scope_changes_and_swapped_sources(self):
        spec = draft("juniper-wash-reproduction", "print")
        for path, value in [
            (("purpose",), "Other task"), (("status",), "approved"), (("id",), "trial-juniper-wash-woodland-print"),
            (("id",), "trial-juniper-wash-reproduction-web"), (("print", "trim_height_in"), 9),
            (("limits", "max_repairs_total"), 1), (("style", "profile_id"), "atlas-survey-v1"),
            (("medium_rationale",), "Change the scale"), (("layers", 0, "required"), False),
            (("sources",), draft("copper-vale-woodland", "print")["sources"]),
        ]:
            changed = deepcopy(spec)
            target = changed
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                snapshot(changed)
        with self.assertRaises(ValueError):
            draft("../unknown", "print")
        with self.assertRaises(ValueError):
            draft("copper-vale-crossings", "gis")

    def test_mutating_public_catalog_cannot_change_draft_or_plan(self):
        key = "copper-vale-crossings"
        spec = draft(key, "web")
        data = json.loads(snapshot(spec)[1])
        original = plan_for(spec, data)
        with patch.dict(CASES[key], {"scale": 40000, "family": "overview", "purpose": "Other task"}):
            self.assertEqual(spec, draft(key, "web"))
            self.assertEqual(original, plan_for(spec, data))
        data["features"][0]["properties"]["name"] = "Edited"
        with self.assertRaises(ValueError):
            plan_for(spec, data)

    def test_budget_and_coverage_control_scale_selection(self):
        route = [(0, 0), (4500, 200)]
        self.assertEqual(sheets(route, {}, max_pages=1)[0]["scale"], 50000)
        self.assertEqual(sheets(route, {}, max_pages=2)[0]["scale"], 25000)
        self.assertEqual(sheets(route, {}, scales=(40000, 20000), max_pages=3)[0]["scale"], 20000)
        for invalid in [dict(max_pages=0), dict(max_pages=True), dict(scales=(25001,)),
                        dict(scales=(20000,), max_pages=1), dict(frame_in=(0, 4))]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                sheets(route, {}, **invalid)

    def test_old_atlas_profile_keeps_its_original_layout_shape(self):
        original = legacy_draft("copper-vale", "web")
        manifest, raw = snapshot(original)
        atlas = layout(json.loads(raw), manifest["extent"])
        self.assertEqual(set(atlas), {"crs", "features", "pages"})
        self.assertEqual(set(atlas["pages"][0]), {"extent", "stops", "scale"})
        with self.assertRaises(ValueError):
            case_id(original)
