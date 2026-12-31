"""A3 producer tests. Independent profile and rendered evidence remain with A6."""
from collections import Counter
from copy import deepcopy
import unittest
from unittest.mock import patch

from chart_chandler.contracts import digest
from chart_chandler.data.atlas import PROFILES, draft
from chart_chandler.design import registry


def without(record, key):
    return {k: v for k, v in record.items() if k != key}


class ContextRegistryTests(unittest.TestCase):
    def test_registered_entries_keep_their_historical_order_and_content(self):
        # Captured at 2cdf4a6, before moving the registrations to the shared catalog.
        self.assertEqual(digest(registry.profiles()),
                         "f73f624b00cd577cfa3277e3ba257e04a4bdc409066dab551dbeab72669fc31f")
        self.assertEqual(digest(registry.briefs()),
                         "62aaacf622f30d8ce3cf1b73cb0eebdb256ef65bff33331d0b99261083d16284")

    def test_profiles_are_detached_and_bound_to_the_existing_renderer(self):
        profiles = registry.profiles()
        self.assertEqual({p["profile_id"] for p in profiles}, set(PROFILES))
        for p in profiles:
            self.assertEqual(p["sha256"], digest(without(p, "sha256")))
            self.assertEqual(p["palette"], PROFILES[p["profile_id"]])
            self.assertEqual(set(p["roles"]), set(p["legend"]))
            self.assertEqual(set(p["roles"]), set(p["symbols"]))
            self.assertEqual(p["roles"]["route"], "focus")
            self.assertEqual(p["media"], ["print", "web"])
            if p["grayscale"]:
                for color in p["palette"].values():
                    self.assertEqual(len(set(bytes.fromhex(color[1:]))), 1)
        profiles[0]["palette"]["route"] = "#000000"
        self.assertNotEqual(registry.profiles(), profiles)
        with patch.dict(PROFILES["atlas-ink-v1"], {"route": "#555555"}):
            with self.assertRaises(ValueError):
                registry.profiles()

    def test_briefs_compare_stable_and_controlled_plans(self):
        briefs = registry.briefs()
        self.assertEqual(len({brief["id"] for brief in briefs}), 6)
        self.assertEqual(Counter(b["view"] for b in briefs), {"sheet": 3, "series": 3})
        all_choices = set()
        for brief in briefs:
            baseline = registry.explore(brief, limit=1)
            bounded = registry.explore(brief, limit=2)
            study = registry.explore(brief)
            self.assertEqual(baseline["selected"], brief["baseline"])
            self.assertEqual(len(baseline["candidates"]), 1)
            self.assertLessEqual(len(bounded["candidates"]), 2)
            self.assertEqual(len(study["candidates"]), 1 if brief["constraint"] == "grayscale" else 3)
            self.assertEqual(bounded["selected"], study["selected"])
            self.assertEqual(study["registry_sha256"], digest(registry.profiles()))
            self.assertEqual(study["plan_sha256"], digest(without(study, "plan_sha256")))
            self.assertEqual(study["pages"], baseline["pages"])
            self.assertEqual(len(study["pages"]), 2 if brief["source"] == "copper-vale" else 3)
            registry.verify(study)
            for row in study["candidates"]:
                key = row["profile_id"]
                for medium in ("print", "web"):
                    spec = draft(brief["source"], medium, key)
                    self.assertEqual(spec["status"], "draft")
                    self.assertEqual(row["spec_sha256"][medium], digest(spec))
                all_choices.add((brief["source"], key))
        self.assertEqual(len(all_choices), 6)

    def test_selection_is_driven_by_task_and_series(self):
        # CIELAB endpoint checks help detect channel scaling or white point errors.
        self.assertAlmostEqual(registry._lab("#000000")[0], 0, places=4)
        self.assertAlmostEqual(registry._lab("#FFFFFF")[0], 100, places=4)
        crossing, woodland, mono = registry.briefs()[:3]
        self.assertEqual(registry.explore(crossing)["selected"], "atlas-survey-v1")
        self.assertEqual(registry.explore(woodland)["selected"], "atlas-heath-v1")
        self.assertEqual(registry.explore(mono)["selected"], "atlas-ink-v1")
        continuation = registry.explore(woodland, series_profile="atlas-survey-v1")
        self.assertEqual(continuation["selected"], "atlas-survey-v1")
        self.assertEqual(len(continuation["candidates"]), 1)
        self.assertEqual(len(continuation["excluded"]), 2)
        with self.assertRaises(ValueError):
            registry.explore(mono, series_profile="atlas-heath-v1")

    def test_seed_changes_order_but_never_the_task_choice(self):
        brief = registry.briefs()[0]
        first = registry.explore(brief, seed=23)
        self.assertEqual(first, registry.explore(brief, seed=23))
        orders = set()
        for seed in range(5):
            trial = registry.explore(brief, seed=seed)
            self.assertEqual(first["selected"], trial["selected"])
            orders.add(tuple(p["profile_id"] for p in trial["candidates"]))
        self.assertGreater(len(orders), 1)

    def test_unregistered_input_and_unsupported_adapter_are_refused(self):
        brief = registry.briefs()[0]
        for opts in ({"limit": 0}, {"limit": True}, {"limit": 4}, {"seed": -1},
                     {"seed": 2**31}, {"seed": 1.5}, {"series_profile": "invented"}):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                registry.explore(brief, **opts)
        for change in ({"purpose": "new"}, {"source": "../path"}, {"sheet": True}, {"extra": "text"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                registry.explore(brief | change)
        for violation in ({"scales": [10000]}, {"media": ["web"]}, {"license": "unknown"}):
            profiles = registry.profiles()
            profiles[0].update(violation)
            with patch.object(registry, "profiles", return_value=profiles):
                with self.assertRaises(ValueError):
                    registry.explore(brief)

    def test_recomputed_hash_cannot_hide_edited_plans(self):
        plan = registry.explore(registry.briefs()[0])
        for changes in ({"selected": "atlas-heath-v1"}, {"pages": []}, {"accepted": True},
                        {"excluded": {"unknown": "override"}}, {"registry_sha256": "0"*64}):
            modified = plan | changes
            modified["plan_sha256"] = digest(without(modified, "plan_sha256"))
            with self.assertRaises(ValueError):
                registry.verify(modified)
        changed = deepcopy(plan)
        changed["candidates"][0]["spec_sha256"]["print"] = "f"*64
        changed["plan_sha256"] = digest(without(changed, "plan_sha256"))
        with self.assertRaises(ValueError):
            registry.verify(changed)
