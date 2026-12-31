"""Check producer ranking, reproducibility and display precision on synthetic plans."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import digest
from chart_chandler.design import registry
from chart_chandler.design.color import delta_e00
from scripts.atlas_experiment import plan, verify_plans


class ColorTests(TestCase):
    def test_ciede2000_reference_and_neutral_cases(self):
        # Sharma, Wu & Dalal, https://hajim.rochester.edu/ece/sites/gsharma/ciede2000/
        # Blue rotation, zero chroma and a hue change on either side of 180°.
        for first, second, expected in [
            ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
            ((50, 0, 0), (50, -1, 2), 2.3669),
            ((50, 2.49, -.001), (50, -2.49, .0010), 7.1792),
            ((50, 2.49, -.001), (50, -2.49, .0011), 7.2195),
            ((45, 0, 0), (55, 0, 0), 10),
            ((50, 0, 0), (50, 0, 0), 0),
        ]:
            self.assertAlmostEqual(delta_e00(first, second), expected, places=4)
            self.assertAlmostEqual(delta_e00(second, first), expected, places=4)

    def test_color_pair_reverses_shortlist_and_choice(self):
        # Substitute only the swatches for a synthetic crossing. Use the real
        # measurement and ranking paths, without modifying the pinned profiles.
        swatches = {"atlas-survey-v1": "#555555", "atlas-heath-v1": "#F0C040", "atlas-ink-v1": "#FF0000"}
        replacements = {palette["route"]: swatches[key] for key, palette in registry.PROFILES.items()}
        measure = registry._contrast

        def compare(task, palette, version):
            sample = dict(route=replacements[palette["route"]], stream="#1F6F9D")
            return measure(task, sample, version)

        with patch.object(registry, "_contrast", compare):
            task = registry.briefs()[0]
            before = registry.explore(task, version="atlas-exploration-1", limit=2)
            after = registry.explore(task, limit=2)
        self.assertEqual(before["selected"], "atlas-ink-v1")
        self.assertIn("atlas-heath-v1", before["excluded"])
        self.assertEqual(after["selected"], "atlas-heath-v1")
        self.assertIn("atlas-ink-v1", after["excluded"])

    def test_nearly_equal_values_and_baseline_tie(self):
        task = registry.briefs()[0]
        for seed in (0, 731):
            with patch.object(registry, "delta_e00", side_effect=[10.001, 10.002, 10.003]):
                result = registry.explore(task, seed=seed, limit=2)
            self.assertEqual(result["selected"], "atlas-heath-v1")
            self.assertIn("atlas-ink-v1", result["excluded"])
            self.assertIn("10.00 ΔE00", result["reason"])
            self.assertCountEqual([c["delta_e00"] for c in result["candidates"]], [10.001, 10.003])
            with patch.object(registry, "delta_e00", return_value=10):
                self.assertEqual(registry.explore(task, seed=seed)["selected"], task["baseline"])

    def test_replay_preserves_original_records_and_refuses_mixed_versions(self):
        old = plan(731, version="atlas-exploration-1")
        verify_plans(old, digest(old))
        woods = old["tasks"][1]["baseline"]
        self.assertEqual(woods["candidates"][0]["delta_e76"], 10.41)
        self.assertNotIn("delta_e00", woods["candidates"][0])
        self.assertNotIn("colorimetry", woods)
        self.assertIn("10.41 ΔE76", woods["reason"])
        new = plan(731)
        verify_plans(new, digest(new))
        current = new["tasks"][1]["baseline"]
        self.assertEqual(current["version"], "atlas-exploration-2")
        self.assertIn("10.00 ΔE00 and 10.41 ΔE76", current["reason"])
        self.assertEqual(current["candidates"][0]["spec_sha256"], woods["candidates"][0]["spec_sha256"])
        new["tasks"][1]["baseline"] = woods
        with self.assertRaises(ValueError):
            verify_plans(new, digest(new))

    def test_changed_measurement_metadata_or_version_is_not_replayable(self):
        current = registry.explore(registry.briefs()[0])
        for key, value in (("version", "atlas-exploration-3"), ("version", "atlas-exploration-1"),
                           ("colorimetry", current["colorimetry"] | {"kL": 2})):
            changed = deepcopy(current)
            changed[key] = value
            del changed["plan_sha256"]
            with self.assertRaises(ValueError):
                registry.verify(dict(changed, plan_sha256=digest(changed)))
