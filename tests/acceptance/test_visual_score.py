"""A6. Use fabricated packets to exercise both visual tasks and their matched controls."""
from copy import deepcopy
import unittest

from chart_chandler.evaluate.visual_score import score


def _sample(n=6):
    key, answers = [], []
    for pair, kind in enumerate(("association", "hierarchy") * n):
        names = ["Crag", "Glade", "Ferry", "Ford"]
        for target in (names[pair % 4] if kind == "association" else "route", None):
            packet = dict(id=f"q{len(key)}", sha256=f"{len(key):064x}", kind=kind if target else None)
            key.append(dict(**packet, names=names.copy(), target=target, pair=str(pair)))
            answers.append(dict(**packet, feature=target, verdict="concern" if target else "clear"))
    return key, answers


class VisualScore(unittest.TestCase):
    def test_order_independent_and_non_mutating(self):
        key, answers = _sample()
        key[1]["names"].reverse()
        before = deepcopy((key, answers))
        result = score(key, answers[::-1])
        self.assertEqual((key, answers), before)
        self.assertEqual(result["pairs"], dict(total=12, correct=12, accuracy=1))
        self.assertEqual(result["controls"]["clear"], 12)
        self.assertEqual(result["screen"], dict(min_pairs_per_kind=6, min_recall_per_kind=.75,
                                                max_false_alarms=0, complete=True, criteria_met=True))
        self.assertFalse(score(*_sample(5))["screen"]["criteria_met"])
        small = score(key[:2], answers[:2])
        self.assertIsNone(small["by_kind"]["hierarchy"]["recall"])
        self.assertIsNone(small["controls_by_kind"]["hierarchy"]["clear_rate"])

    def test_no_pooled_rescue_or_downward_rounding(self):
        for i in (0, 2):
            key, answers = _sample()
            answers[i].update(verdict="clear", kind=None, feature=None)
            self.assertTrue(score(key, answers)["screen"]["criteria_met"])
            answers[i+4].update(verdict="clear", kind=None, feature=None)
            result = score(key, answers)
            self.assertEqual(result["faults"]["recall"], 10/12)
            self.assertEqual(result["by_kind"][key[i]["kind"]]["recall"], 4/6)
            self.assertTrue(result["screen"]["complete"])
            self.assertFalse(result["screen"]["criteria_met"])

    def test_wrong_diagnosis_wrong_name_and_matched_false_alarm(self):
        key, answers = _sample()
        answers[0].update(feature="Ford")
        answers[2].update(kind="association", feature="Glade")
        answers[3].update(verdict="concern", kind="association", feature="Ford")
        answers[4].update(kind="hierarchy", feature="route")
        result = score(key[::-1], answers)
        self.assertEqual(result["by_kind"]["association"]["wrong_feature"], 1)
        self.assertEqual(result["faults"]["wrong_kind"], 2)
        self.assertEqual(result["controls_by_kind"]["hierarchy"]["false_alarms"], 1)
        self.assertEqual(result["controls"]["false_alarm_rate"], 1/12)
        self.assertEqual(result["pairs"]["correct"], 9)

    def test_single_false_alarm_disqualifies_a_complete_screen(self):
        key, answers = _sample()
        answers[1].update(verdict="concern", kind="hierarchy", feature="route")
        result = score(key, answers)
        self.assertEqual(result["faults"]["recall"], 1)
        self.assertEqual(result["controls_by_kind"]["association"]["false_alarms"], 1)
        self.assertTrue(result["screen"]["complete"])
        self.assertFalse(result["screen"]["criteria_met"])

    def test_missing_abstained_invalid_each_block_a_pass(self):
        key, answers = _sample()
        for i, group in enumerate(("faults", "controls")):
            for expected, change in (("missing", None), ("abstained", dict(verdict="abstain", feature=None, kind=None)),
                                     ("invalid", dict(verdict="concern", feature="route", kind="association"))):
                with self.subTest(group=group, expected=expected):
                    others = answers[:i] + answers[i+1:]
                    result = score(key, others if change is None else [*others, answers[i] | change])
                    self.assertEqual(result[group][expected], 1)
                    self.assertEqual(result[group]["total"], 12)
                    self.assertGreater(result["faults"]["recall"], .75)
                    self.assertFalse(result["screen"]["complete"])
                    self.assertFalse(result["screen"]["criteria_met"])

    def test_invalid_findings_remain_in_denominator(self):
        key, answers = _sample()
        for change in (dict(kind="hierarchy"), dict(feature="route"), dict(feature="sheet"),
                       dict(feature="crag"), dict(feature=[]), dict(kind=[]), dict(kind="stream"),
                       dict(verdict="abstain"), dict(verdict="clear"), dict(verdict="yes")):
            with self.subTest(change=change):
                result = score(key, [answers[0] | change, *answers[1:]])
                self.assertEqual(result["cases"][0]["outcome"], "invalid")
                self.assertEqual(result["by_kind"]["association"]["recall"], 5/6)
                self.assertEqual(result["pairs"]["correct"], 11)
                self.assertFalse(result["screen"]["criteria_met"])

    def test_reject_unbound_or_duplicate_packets(self):
        key, answers = _sample(1)
        for invalid in ([], key*2, key[:-1], None):
            with self.subTest(key=invalid), self.assertRaises(ValueError):
                score(invalid, [])
        for change in (dict(pair=""), dict(pair="1"), dict(sha256=key[1]["sha256"]), dict(sha256="z"*64),
                       dict(names=["Crag", "Glade", "Ferry", "Elsewhere"]), dict(target="route"),
                       dict(target=None), dict(kind=None), dict(kind="hierarchy"), dict(kind="stream"),
                       dict(kind=None, target=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                score([key[0] | change, *key[1:]], [])
        for invalid in (answers*2, [answers[0] | dict(id="other")], [answers[0] | dict(sha256=key[1]["sha256"])],
                        [answers[0] | dict(extra=True)]):
            with self.subTest(answers=invalid), self.assertRaises(ValueError):
                score(key, invalid)

    def test_reserved_names_and_colliding_names_make_bad_keys(self):
        for name in (" Route ", "sheet", "CRAG", "", None):
            key, _ = _sample(1)
            for case in key:
                case["names"][-1] = name
            with self.subTest(name=name), self.assertRaises(ValueError):
                score(key, [])
