"""A6. Invented codes for open critique, independent of the printer and analysts."""
from itertools import product
from unittest import TestCase

from chart_chandler.evaluate.judgment_score import score


def _assignment(repeats=2):
    names = ["Aster", "Bay", "Cove", "Dawn", "Elm", "Fell"]
    key, answers = [], []
    for family, reason, index in product(("transit", "ferry", "hike"), ("association", "contrast"), range(repeats)):
        for kind in (reason, None):
            packet = dict(id=str(len(key)), sha256=f"{len(key):064x}", kind=kind)
            target = names[index] if kind else None
            key.append(dict(packet, names=names.copy(), target=target, family=family, pair=f"{family}-{reason}-{index}"))
            answers.append(dict(packet, verdict="concern" if kind else "clear", feature=target))
    return key, answers


class JudgmentScore(TestCase):
    def test_complete_study_and_practice_differ_even_with_perfect_answers(self):
        key, answers = _assignment()
        report = score(key[::-1], answers)
        self.assertEqual(report["screen"], dict(min_pairs_per_kind=6, min_recall_per_kind=.75, max_false_alarms=0,
                                                complete=True, criteria_met=True))
        self.assertEqual(report["pairs"], dict(total=12, correct=12, accuracy=1))
        self.assertEqual(report["by_kind"]["contrast"]["hits"], 6)
        self.assertEqual(report["by_family"]["hike"]["controls"]["clear"], 4)
        practice = score(*_assignment(1))
        self.assertEqual(practice["pairs"]["correct"], 6)
        self.assertFalse(practice["screen"]["criteria_met"])

    def test_other_concerns_on_controls_are_neither_false_alarms_nor_clear(self):
        key, answers = _assignment()
        answers[1].update(verdict="concern", feature=None, kind="other")
        answers[13].update(verdict="concern", feature="legend", kind="other")
        report = score(key, answers[::-1])
        controls = report["controls"]
        self.assertEqual((controls["other_concerns"], controls["clear"], controls["false_alarms"]), (2, 10, 0))
        self.assertEqual(controls["clear_rate"], 10/12)
        self.assertTrue(report["screen"]["criteria_met"])
        self.assertEqual(report["pairs"]["correct"], 10)
        self.assertEqual(report["by_family"]["ferry"]["controls_by_kind"]["contrast"]["other_concerns"], 1)
        answers[1].update(kind="contrast")
        result = score(key, answers)
        self.assertEqual(result["controls_by_kind"]["association"]["false_alarms"], 1)
        self.assertFalse(result["screen"]["criteria_met"])

    def test_disputed_controls_block_screen_even_if_all_faults_are_identified(self):
        key, answers = _assignment()
        for category in ("other", "unresolved"):
            for answer in answers[1::2]:
                answer.update(verdict="concern", feature=None, kind=category)
            report = score(key, answers)
            clean = report["controls"]
            disputed = category == "unresolved"
            self.assertEqual(clean["total"], 12)
            self.assertEqual((clean["clear"], clean["false_alarms"], report["pairs"]["correct"]), (0, 0, 0))
            self.assertEqual((clean["other_concerns"], clean["unresolved"]), (0, 12) if disputed else (12, 0))
            self.assertEqual(report["screen"]["complete"], not disputed)
            self.assertEqual(report["screen"]["criteria_met"], not disputed)
            family = report["by_family"]["transit"]
            self.assertEqual(family["controls_by_kind"]["contrast"]["unresolved"], 2 if disputed else 0)

    def test_disputed_reason_preserves_direct_location_and_counts_no_diagnosis(self):
        key, answers = _assignment()
        answers[0].update(kind="unresolved")
        answers[4].update(kind="unresolved", feature=None)
        result = score(key, answers)
        self.assertEqual(result["cases"][0]["outcome"], "unresolved")
        self.assertEqual(result["pairs"]["correct"], 10)
        self.assertEqual(result["faults"]["unresolved"], 2)
        self.assertEqual(result["faults"]["unresolved_localized"], 1)
        self.assertEqual(result["by_kind"]["association"]["unresolved"], 1)
        self.assertEqual(result["by_kind"]["contrast"]["recall"], 5/6)
        row = result["by_family"]["transit"]["faults"]
        self.assertEqual((row["localized"], row["reason_correct"], row["unresolved"]), (3, 2, 2))
        self.assertEqual((row["wrong_feature"], row["wrong_kind"], row["wrong_both"]), (0, 0, 0))
        self.assertFalse(result["screen"]["complete"])
        self.assertFalse(result["screen"]["criteria_met"])

    def test_location_and_reason_are_separate_even_for_free_text_or_missing_feature(self):
        key, answers = _assignment()
        answers[0].update(kind="other")
        answers[2].update(feature=None)
        answers[4].update(feature="unprinted", kind="association")
        report = score(key, answers)
        self.assertEqual([row["outcome"] for row in report["cases"][:6:2]],
                         ["wrong_kind", "wrong_feature", "wrong_both"])
        faults = report["by_family"]["transit"]["faults"]
        self.assertEqual((faults["hits"], faults["localized"], faults["reason_correct"]), (1, 2, 2))
        self.assertEqual((faults["wrong_kind"], faults["wrong_feature"], faults["wrong_both"]), (2, 2, 1))
        self.assertEqual(report["faults"]["recall"], .75)
        self.assertTrue(report["screen"]["complete"])
        self.assertFalse(report["screen"]["criteria_met"])  # Pooled recall hides two missed associations.
        answers[0].update(kind="association")
        self.assertTrue(score(key, answers)["screen"]["criteria_met"])

    def test_omissions_and_bad_decisions_stay_in_the_denominator(self):
        key, answers = _assignment()
        for index, group in enumerate(("faults", "controls")):
            for field, edit in (("missing", None), ("abstained", dict(verdict="abstain", feature=None, kind=None)),
                                ("invalid", dict(verdict="concern", kind="contrast", feature="  ")),
                                ("invalid", dict(verdict="clear", feature="Elm")),
                                ("invalid", dict(verdict="concern", kind="spacing"))):
                with self.subTest(index=index, edit=edit):
                    replies = answers.copy()
                    original = replies.pop(index)
                    if edit:
                        replies.append(original | edit)
                    report = score(key, replies)
                    self.assertEqual(report[group][field], 1)
                    self.assertEqual(report[group]["total"], 12)
                    self.assertEqual(report["pairs"]["correct"], 11)
                    self.assertFalse(report["screen"]["complete"])
                    self.assertFalse(report["screen"]["criteria_met"])

    def test_assignments_require_bound_pairs_and_balanced_cells(self):
        key, answers = _assignment()
        for edit in (dict(pair=""), dict(pair=key[2]["pair"]), dict(names=key[0]["names"][:-1]),
                     dict(names=[*key[0]["names"][:-1], "Harbor"]), dict(target="Harbor"), dict(kind="other"),
                     dict(sha256=""), dict(sha256=key[1]["sha256"]), dict(family="city"), dict(family="hike")):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                score([key[0] | edit, *key[1:]], [])
        # Switch kinds in two families. The margins still balance, but two cells are short.
        unbalanced = key.copy()
        unbalanced[0], unbalanced[12] = key[0] | dict(kind="contrast"), key[12] | dict(kind="association")
        for invalid in ([], key[:-1], key[:-2], key*2, unbalanced):
            with self.assertRaises(ValueError):
                score(invalid, [])
        for invalid in (answers*2, [answers[0] | dict(id="alien")], [answers[0] | dict(sha256=key[1]["sha256"])]):
            with self.assertRaises(ValueError):
                score(key, invalid)
