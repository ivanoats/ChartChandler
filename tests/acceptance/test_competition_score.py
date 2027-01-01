"""A6. Independent five-stop examples. No maps, external answers or models."""
from copy import deepcopy
from unittest import TestCase

from chart_chandler.evaluate.competition_score import score


def _packets(n=8):
    key, answers = [], []
    names = ["Ash Point", "Bay Hill", "Cedar", "Elm", "Fir"]
    for layer in ("road", "stream"):
        for leg in range(n):
            for kind in (layer, None):
                target = names[leg % 4] if kind else None
                packet = dict(id=str(len(key)), sha256=f"{len(key):064x}", kind=kind)
                key.append(dict(packet, pair=f"{layer}-{leg}", names=names.copy(), target=target))
                answers.append(dict(packet, feature=target, verdict="concern" if kind else "clear"))
    return key, answers


class CompetitionScore(TestCase):
    def test_exact_hits_on_both_layers_and_all_controls(self):
        key, answers = _packets()
        before = deepcopy((key, answers))
        result = score(key[::-1], answers)
        self.assertEqual((key, answers), before)
        self.assertEqual(result["screen"], dict(min_pairs_per_kind=8, min_recall_per_kind=.75,
                                                max_false_alarms=0, complete=True, criteria_met=True))
        self.assertEqual(result["pairs"], dict(total=16, correct=16, accuracy=1))
        self.assertEqual(result["controls"]["clear"], 16)
        self.assertEqual(result["by_kind"]["stream"]["hits"], 8)
        self.assertFalse(score(*_packets(7))["screen"]["criteria_met"])
        subset = score(key[:16], answers[:16])
        self.assertIsNone(subset["by_kind"]["stream"]["recall"])
        self.assertFalse(subset["screen"]["criteria_met"])

    def test_location_and_layer_report_separately_but_only_exact_answers_pass(self):
        key, answers = _packets()
        answers[0].update(kind="stream")
        answers[2].update(feature="Fir")
        answers[4].update(feature="Elm", kind="stream")
        result = score(key, answers)
        self.assertEqual([row["outcome"] for row in result["cases"][:6:2]],
                         ["wrong_kind", "wrong_feature", "wrong_both"])
        road = result["by_kind"]["road"]
        self.assertEqual((road["detected"], road["localized"], road["layer_correct"]), (8, 6, 6))
        self.assertEqual((road["wrong_feature"], road["wrong_kind"], road["wrong_both"]), (2, 2, 1))
        self.assertEqual((road["hits"], road["misses"], road["total"]), (5, 3, 8))
        self.assertEqual(result["faults"]["localized"], 14)
        self.assertEqual(result["faults"]["recall"], 13/16)
        self.assertEqual(result["pairs"]["correct"], 13)
        self.assertTrue(result["screen"]["complete"])
        self.assertFalse(result["screen"]["criteria_met"])

    def test_exact_threshold_in_each_layer_without_pooled_rescue(self):
        key, answers = _packets()
        for i in (0, 2, 16, 18):
            answers[i].update(verdict="clear", feature=None, kind=None)
        boundary = score(key, answers)
        self.assertTrue(boundary["screen"]["criteria_met"])
        self.assertEqual(boundary["faults"]["detected"], 12)
        self.assertEqual(boundary["faults"]["clear"], 4)
        answers[16] = _packets()[1][16]
        answers[4].update(verdict="clear", feature=None, kind=None)
        unbalanced = score(key, answers)
        self.assertEqual(unbalanced["faults"]["recall"], .75)
        self.assertFalse(unbalanced["screen"]["criteria_met"])

    def test_false_alarm_tracks_control_pair_even_when_guessed_layer_differs(self):
        key, answers = _packets()
        answers[1].update(verdict="concern", feature="Fir", kind="stream")
        result = score(key[::-1], answers[::-1])
        self.assertEqual(result["controls_by_kind"]["road"]["false_alarms"], 1)
        self.assertEqual(result["controls_by_kind"]["stream"]["false_alarms"], 0)
        self.assertEqual(result["controls"]["false_alarm_rate"], 1/16)
        self.assertEqual(result["pairs"]["correct"], 15)
        self.assertFalse(result["screen"]["criteria_met"])

    def test_missing_abstentions_and_invalid_replies_cannot_improve_the_rate(self):
        key, answers = _packets()
        for index, group in enumerate(("faults", "controls")):
            for status, edit in (("missing", None), ("abstained", dict(verdict="abstain", kind=None, feature=None)),
                                 ("invalid", dict(verdict="concern", kind="stream", feature="sheet"))):
                with self.subTest(group=group, status=status):
                    replies = answers.copy()
                    reply = replies.pop(index)
                    if edit:
                        replies.append(reply | edit)
                    result = score(key, replies)
                    self.assertEqual(result[group][status], 1)
                    self.assertEqual(result[group]["total"], 16)
                    self.assertEqual(result["pairs"]["correct"], 15)
                    self.assertFalse(result["screen"]["complete"])
                    self.assertFalse(result["screen"]["criteria_met"])

    def test_only_printed_names_and_known_competitors_can_count_as_detections(self):
        key, answers = _packets()
        for edit in (dict(kind="water"), dict(feature="route"), dict(feature="ash point"),
                     dict(kind=[]), dict(feature=None), dict(verdict="clear"), dict(feature="sheet")):
            with self.subTest(edit=edit):
                result = score(key, [answers[0] | edit])
                self.assertEqual(result["faults"]["invalid"], 1)
                self.assertEqual(result["faults"]["detected"], 0)
                self.assertEqual(result["faults"]["localized"], 0)
                self.assertEqual(result["faults"]["layer_correct"], 0)

    def test_malformed_assignments_and_packet_rebinding_fail_closed(self):
        key, answers = _packets(1)
        short = [dict(row, names=row["names"][:4]) for row in key]
        for invalid in (short, key[:-1], key*2, [key[0] | dict(kind="water"), *key[1:]],
                        [key[0] | dict(sha256=key[1]["sha256"]), *key[1:]]):
            with self.assertRaises(ValueError):
                score(invalid, [])
        for invalid in (answers*2, [answers[0] | dict(id="other")],
                        [answers[0] | dict(sha256=answers[2]["sha256"], kind="water")]):
            with self.assertRaises(ValueError):
                score(key, invalid)
