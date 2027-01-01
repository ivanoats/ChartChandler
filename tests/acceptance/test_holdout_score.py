"""A6. Exercise the scorer without drawing maps or asking any model."""
from copy import deepcopy
import unittest

from chart_chandler.evaluate.holdout_score import score


def sample(repeats=1):
    key, replies = [], []
    for i, layer in enumerate(("stream", "road", "water") * repeats):
        for kind in (layer, None):
            names = ["Wharf", "Pier", "Gap", "Basin"]
            target = names[i % len(names)] if kind else None
            packet = dict(id=str(len(key)), sha256=f"{len(key):064x}")
            key.append(dict(**packet, pair=f"p{i}", names=names, target=target, kind=kind))
            replies.append(dict(**packet, verdict="concern" if kind else "clear", feature=target, kind=kind))
    return key, replies


class HoldoutScore(unittest.TestCase):
    def test_perfect_results_are_order_independent_but_small_samples_are_insufficient(self):
        key, answers = sample()
        key[1]["names"].reverse()
        before = deepcopy((key, answers))
        result = score(key, answers[::-1])
        self.assertEqual((key, answers), before)
        self.assertEqual(result["pairs"], dict(total=3, correct=3, accuracy=1))
        self.assertEqual(result["faults"]["recall"], 1)
        self.assertEqual(result["controls"]["clear_rate"], 1)
        self.assertFalse(result["screen"]["criteria_met"])
        self.assertIsNone(score(key[:2], [])["by_kind"]["water"]["recall"])

    def test_wrong_feature_takes_precedence_and_control_errors_stay_visible(self):
        key, answers = sample()
        answers[0].update(feature="route", kind="water")
        answers[1].update(verdict="concern", feature="Pier", kind="stream")
        answers[2].update(kind="water")
        answers[3].update(verdict="abstain")
        answers[4].update(verdict="clear", feature=None, kind=None)
        result = score(key, answers[:-1])
        self.assertEqual([row["outcome"] for row in result["cases"]],
                         ["wrong_feature", "false_alarm", "wrong_kind", "abstained", "clear", "missing"])
        self.assertEqual(result["faults"], dict(total=3, hits=0, misses=3, wrong_feature=1, wrong_kind=1,
                                                clear=1, abstained=0, missing=0, invalid=0, recall=0))
        self.assertEqual(result["controls"], dict(total=3, clear=0, false_alarms=1, abstained=1, missing=1, invalid=0,
                                                  false_alarm_rate=1/3, clear_rate=0))
        self.assertEqual(result["pairs"]["correct"], 0)

    def test_screen_requires_every_layer_all_decisions_and_no_false_alarms(self):
        key, answers = sample(4)
        answers[0].update(feature="Pier")
        result = score(key, answers)
        self.assertTrue(result["screen"]["criteria_met"])
        self.assertEqual(result["pairs"]["correct"], 11)
        self.assertEqual(result["by_kind"]["stream"]["recall"], .75)
        for i, change in ((6, dict(feature="sheet")), (1, dict(verdict="concern", feature="Gap", kind="road")),
                          (0, dict(verdict="abstain", feature=None, kind=None))):
            trial = deepcopy(answers)
            trial[i].update(change)
            with self.subTest(i=i):
                self.assertFalse(score(key, trial)["screen"]["criteria_met"])
        incomplete = score(key, answers[1:])
        self.assertEqual(incomplete["faults"]["missing"], 1)
        self.assertEqual(incomplete["faults"]["misses"], 1)
        self.assertFalse(incomplete["screen"]["criteria_met"])

    def test_key_rejects_duplicate_packets_unpaired_maps_and_ambiguous_targets(self):
        key, answers = sample()
        for bad in ([], key[1:], key*2, [None], None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                score(bad, [])
        for change in (dict(id=""), dict(pair=[]), dict(pair="p2"), dict(sha256="z"*64),
                       dict(sha256=key[1]["sha256"]), dict(names=["Wharf", "Pier", "Gap", "Elsewhere"]),
                       dict(names=["Wharf", "Pier", "Gap", "gap"]), dict(names=["Wharf", None, "Gap", "Hill"]),
                       dict(target="route"), dict(kind="river"), dict(kind=None), dict(kind=None, target=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                score([key[0] | change, *key[1:]], [])
        with self.assertRaises(ValueError):
            score(key, answers * 2)

    def test_reject_unbound_or_structurally_corrupt_replies(self):
        key, answers = sample()
        for change in (dict(id="foreign"), dict(sha256=answers[1]["sha256"]), dict(extra=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                score(key, [answers[0] | change])
        for field in answers[0]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                score(key, [{k: v for k, v in answers[0].items() if k != field}])

    def test_bound_but_invalid_findings_count_as_incomplete_and_keep_other_scores(self):
        key, answers = sample(4)
        for change in (dict(verdict="yes"), dict(verdict="abstain"), dict(verdict="clear"),
                       dict(kind=None), dict(kind="river"), dict(feature=[]), dict(feature="Other"),
                       dict(feature=None), dict(verdict="clear", kind=None),
                       dict(verdict="abstain", feature=None)):
            with self.subTest(change=change):
                result = score(key, [answers[0] | change, *answers[1:]])
                self.assertEqual(result["cases"][0]["outcome"], "invalid")
                self.assertEqual(result["faults"]["invalid"], 1)
                self.assertEqual(result["faults"]["misses"], 1)
                self.assertEqual(result["by_kind"]["stream"]["invalid"], 1)
                self.assertEqual(result["by_kind"]["stream"]["recall"], .75)
                self.assertEqual(result["pairs"]["correct"], 11)
                self.assertFalse(result["screen"]["complete"])
                self.assertFalse(result["screen"]["criteria_met"])

    def test_invalid_or_abstained_control_cannot_clear_the_screen(self):
        key, answers = sample(4)
        for change, expected in ((dict(feature="Wharf"), "invalid"), (dict(verdict="abstain"), "abstained")):
            with self.subTest(change=change):
                result = score(key, [answers[0], answers[1] | change, *answers[2:]])
                self.assertEqual(result["controls"][expected], 1)
                self.assertEqual(result["controls"]["clear_rate"], 11/12)
                self.assertEqual(result["controls"]["false_alarms"], 0)
                self.assertEqual(result["pairs"]["correct"], 11)
                self.assertFalse(result["screen"]["complete"])
                self.assertFalse(result["screen"]["criteria_met"])

    def test_each_class_must_meet_three_quarters_without_rounding_down(self):
        for kind in ("stream", "road", "water"):
            key, answers = sample(7)
            layer = [reply for reply in answers if reply["kind"] == kind]
            for reply in layer[:2]:
                reply.update(verdict="clear", feature=None, kind=None)
            result = score(key, answers)
            with self.subTest(kind=kind):
                self.assertEqual(result["by_kind"][kind]["recall"], 5/7)
                self.assertGreater(result["faults"]["recall"], .75)
                self.assertTrue(result["screen"]["complete"])
                self.assertFalse(result["screen"]["criteria_met"])
