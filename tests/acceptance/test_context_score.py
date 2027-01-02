"""Synthetic answer tables independent of the context printer and plan."""
from itertools import product
from unittest import TestCase

from chart_chandler.evaluate.context_score import score


def assignment(n=3):
    key, answers = [], []
    for family, side in product(("island", "woodland"), ("left", "right")):
        for i in range(n + 1):
            group = f"{100 + len(key):024x}"
            for condition in (("control",) if i == n else ("neutral", "supporting", "opposing")):
                packet = dict(id=f"{len(key):024x}", sha256=f"{len(key):064x}")
                key.append(dict(packet, group=group, family=family, target=side, condition=condition, name=f"Bay {i}"))
                answers.append(dict(packet, choice=side))
    return key, answers


class ContextScore(TestCase):
    def test_practice_study_and_standalone_controls(self):
        for n, mode in ((1, "practice"), (3, "study")):
            key, answers = assignment(n)
            answers[-1]["choice"] = "left"
            result = score(key, answers[::-1])
            self.assertEqual(result["mode"], mode)
            self.assertEqual(result["controls"]["correct"], 3)
            self.assertEqual(result["by_family"]["woodland"]["controls"]["wrong"], 1)
            self.assertEqual(len(result["cases"]), 12 * n + 4)
            for row in result["by_condition"].values():
                self.assertEqual((row["total"], row["correct"], row["left"], row["right"]), (4*n, 4*n, 2*n, 2*n))
            for row in result["transitions"].values():
                self.assertEqual((row["total"], row["persistent_correct"], row["net_change"]), (4*n, 4*n, 0))

    def test_identical_margins_can_hide_opposite_switches(self):
        key, answers = assignment()
        answers[0]["choice"] = answers[4]["choice"] = "right"
        result = score(key[::-1], answers)
        self.assertEqual(result["by_condition"]["neutral"], result["by_condition"]["supporting"])
        shift = result["transitions"]["supporting"]
        self.assertEqual((shift["gains"], shift["losses"], shift["persistent_correct"]), (1, 1, 10))
        self.assertEqual((shift["wrong_way_switches"], shift["corrections"], shift["accuracy_delta"]), (1, 1, 0))
        self.assertEqual(result["by_family"]["island"]["transitions"]["opposing"]["net_change"], 1)
        self.assertEqual(result["by_family"]["woodland"]["transitions"]["supporting"]["net_change"], 0)

    def test_nonanswers_stay_in_denominators_without_becoming_side_switches(self):
        key, answers = assignment(1)
        answers[0]["choice"] = "unsure"
        answers[1]["choice"] = None
        answers[3]["choice"] = []
        answers[5]["choice"] = "unsure"
        del answers[9]
        result = score(key, answers)
        self.assertEqual([r["outcome"] for r in result["cases"][:4]], ["unsure", "invalid", "correct", "invalid"])
        self.assertEqual(result["by_condition"]["supporting"],
                         dict(total=4, correct=1, wrong=0, unsure=1, invalid=1, missing=1, accuracy=.25, left=0, right=1))
        shift = result["transitions"]["supporting"]
        self.assertEqual((shift["losses"], shift["wrong_way_switches"], shift["accuracy_delta"]), (2, 0, -.5))
        gain = result["transitions"]["opposing"]
        self.assertEqual((gain["gains"], gain["corrections"], gain["net_change"]), (1, 0, 1))
        self.assertIn(dict(before="unsure", after="correct", count=1), gain["matrix"])
        self.assertEqual(result["controls"]["accuracy"], .75)
        self.assertEqual(score(key, [])["by_condition"]["neutral"]["missing"], 4)

    def test_responses_must_bind_one_to_one(self):
        key, answers = assignment()
        for edit in (dict(id="f"*24), dict(sha256=key[1]["sha256"]), dict(extra="yes")):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                score(key, [answers[0] | edit])
        for malformed in (answers * 2, {}, [dict(id=key[0]["id"])], [None]):
            with self.assertRaises(ValueError):
                score(key, malformed)

    def test_reject_contaminated_or_unbalanced_groups(self):
        key, _ = assignment()
        for edit in (dict(id="x"), dict(sha256="abcdef"), dict(group=None), dict(name=" "),
                     dict(name="Other"), dict(family="woodland"), dict(target="right"),
                     dict(sha256=key[1]["sha256"]), dict(condition="supporting"), dict(condition="none"),
                     dict(condition="control"), dict(group=key[-1]["group"]), dict(extra="yes")):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                score([key[0] | edit, *key[1:]], [])
        # Preserve the family and side margins while changing the crossed cell counts.
        skewed = [dict(row, target="right" if i < 3 else "left") if i < 3 or 30 <= i < 33 else row
                  for i, row in enumerate(key)]
        for bad in ([], key * 2, key[1:], key[3:], key[:-1], assignment(2)[0], skewed):
            with self.assertRaises(ValueError):
                score(bad, [])
