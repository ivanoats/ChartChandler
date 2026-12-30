"""Numerical controls. No participant input, rendered proof or job ledger."""
from copy import deepcopy
import json
from random import Random
from unittest import TestCase

from chart_chandler.evaluate.pilot_metrics import plan, summarize


def controls(*, paired=True):
    rows = []
    for i in range(12):
        for j in range(4):
            for condition in (["deterministic", "control-b"] if paired else ["deterministic"]):
                alternate = condition == "control-b"
                rows.append(dict(
                    brief=f"task-{i}", family=f"purpose-{i // 3}", slot=f"slot-{j}", condition=condition,
                    correct=alternate and j < i % 3, seconds=10 + i + j + 2 * alternate,
                    confidence=j + 1, preference=["deterministic", "control-b", "tie", "none"][j] if paired else "none",
                    ratings=dict(geographic_integrity=1 + j // 2, cartographic_craft=1 + i % 5,
                                 aesthetic_quality=5, communication_effectiveness=j + 1),
                ))
    return rows


class PilotMetrics(TestCase):
    def test_design_and_scope(self):
        protocol = plan()
        self.assertTrue(protocol["reviewer_input_pending"])
        self.assertEqual(protocol["accuracy"]["noninferiority_floor"], -0.03)
        self.assertEqual(protocol["seconds"]["equivalence"], [-3, 3])
        report = summarize(controls(paired=False), seed=1)
        self.assertEqual(report["plan"], protocol)
        self.assertEqual(report["counts"], dict(briefs=12, families=4, slots=4, rows=48))
        self.assertEqual(report["mode"], "synthetic_controls")
        self.assertFalse(report["human_participation"])
        self.assertFalse(report["superiority_claim"])
        self.assertIsNone(report["paired"])
        self.assertIsNone(report["study_sample_size"])
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))
        protocol["sensitivity"]["powers"].clear()
        self.assertEqual(plan()["sensitivity"]["powers"], [0.8, 0.9])

    def test_agreement_keeps_all_four_dimensions_separate(self):
        summary = summarize(controls(paired=False), seed=0)["conditions"]["deterministic"]
        self.assertEqual(summary["seconds"]["mean"], 17)
        self.assertEqual(summary["seconds"]["brief_variance"], 13)
        self.assertEqual(summary["accuracy"]["mean"], 0)
        self.assertEqual(summary["confidence"]["mean"], 2.5)
        dimensions = summary["dimensions"]
        self.assertEqual(len(dimensions), 4)
        geographic = dimensions["geographic_integrity"]
        self.assertEqual(geographic["rating_counts"], {"1": 24, "2": 24, "3": 0, "4": 0, "5": 0})
        self.assertAlmostEqual(geographic["exact_agreement"]["mean"], 1/3)
        self.assertAlmostEqual(geographic["mean_absolute_gap"]["mean"], 2/3)
        self.assertAlmostEqual(geographic["fleiss_kappa"], -1/3)
        self.assertEqual(dimensions["cartographic_craft"]["fleiss_kappa"], 1)
        self.assertIsNone(dimensions["aesthetic_quality"]["fleiss_kappa"])
        self.assertEqual(dimensions["communication_effectiveness"]["exact_agreement"]["mean"], 0)

    def test_paired_effects_use_brief_means_and_count_each_preference_once(self):
        report = summarize(controls(), seed=5)
        self.assertIsNone(report["study_sample_size"])
        pair = report["paired"]
        self.assertEqual(pair["comparison"], "control-b")
        self.assertEqual(set(pair["preferences"]), {"deterministic", "control-b", "tie", "none"})
        for category in pair["preferences"].values():
            self.assertEqual(category["count"], 12)
            self.assertEqual(category["share"]["mean"], 0.25)
        effects = pair["differences"]
        self.assertEqual(effects["seconds"]["mean"], 2)
        self.assertEqual(effects["confidence"]["mean"], 0)
        self.assertEqual(effects["accuracy"]["mean"], 0.25)
        self.assertAlmostEqual(effects["accuracy"]["brief_variance"], 0.5/11)
        low, high = effects["accuracy"]["interval_95"]
        self.assertTrue(0 <= low < 0.25 < high <= 0.5)
        sizing = pair["accuracy_sensitivity"]
        self.assertEqual(sizing["within_family_variance"], 0.0625)
        self.assertEqual(sizing["illustrative_briefs"], {"0.8": 200, "0.9": 264})

    def test_no_spurious_precision_from_purpose_mix_or_duplicated_slots(self):
        data = controls()
        for row in data:
            row["correct"] = row["condition"] == "control-b" and row["family"] == "purpose-0"
        pair = summarize(data, seed=34)["paired"]
        accuracy = pair["differences"]["accuracy"]
        self.assertGreater(accuracy["brief_variance"], 0)
        self.assertIsNone(accuracy["interval_95"])
        self.assertEqual(pair["accuracy_sensitivity"]["within_family_variance"], 0)
        self.assertIsNone(pair["accuracy_sensitivity"]["illustrative_briefs"])

    def test_invariant_to_row_order_and_independent_of_global_random_state(self):
        data = controls()
        original = deepcopy(data)
        report = summarize(data, seed=912)
        self.assertEqual(data, original)
        Random(71).shuffle(data)
        self.assertEqual(summarize(data, seed=912), report)
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))

    def test_invalid_values_cannot_change_denominators_or_enter_summaries(self):
        for field, bad_values in {
            "brief": ["", None, "new-id"], "family": ["extra-purpose"], "slot": ["different", []],
            "condition": ["tie", "none", "unknown"], "correct": [0, 1, None, "true"],
            "seconds": [float("inf"), float("nan"), True, -1, 0, 10**400, "4"],
            "confidence": [True, 5.0, 0, 6], "preference": ["unknown", "tie", "none"],
            "ratings": [None, {}, dict.fromkeys(controls()[0]["ratings"], True)],
            "reviewer_email": ["extra-key"],
        }.items():
            for value in bad_values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    data = controls()
                    data[0][field] = value
                    summarize(data, seed=3)
        for seed in [True, None, 1.0, -1, "4"]:
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                summarize(controls(), seed=seed)

    def test_unbalanced_unpaired_and_ambiguous_controls_rejected(self):
        paired = controls()
        single = controls(paired=False)
        no_baseline = [dict(r, condition="other") for r in single]
        uneven = [dict(r, family="purpose-2") if r["brief"] == "task-0" else r for r in single]
        unknown = [dict(r, preference="outside") for r in paired]
        for rows in [[], paired[:-1], paired[1:] + [paired[1]], paired + single, no_baseline,
                     uneven, unknown, [dict(r, preference="tie") for r in single]]:
            with self.assertRaises(ValueError):
                summarize(rows, seed=0)
