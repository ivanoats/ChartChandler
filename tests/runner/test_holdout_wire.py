"""One public question per turn. Exercise the codec without a model or answer key."""
from copy import deepcopy
from unittest import TestCase

from chart_chandler.agents.holdout_wire import decode, wire
from chart_chandler.contracts import ContractValidator


def question():
    centers = {"Fox Spring": [13.4, 60], "Pine Arch": [25, 56], "East Bend": [62, 74], "Bend": [77, 40]}
    return dict(task="Trace the road and stream.", sheet=1, label_centers_percent=centers,
                coordinates="Percent right and down from top left",
                answer=dict(verdict=["clear", "abstain", "concern"], kind=["stream", "road", "water"],
                            feature=sorted(centers), rule="Set kind and feature to null unless reporting a concern."))


CONCERN = dict(verdict="concern", feature="East Bend", kind="stream",
               observation="The stream stops under East Bend.", uncertainty="Thin stroke.")
INVALID = dict(verdict=None, feature=None, kind=None)


class HoldoutWire(TestCase):
    def test_current_names_only_and_no_mutable_aliases(self):
        source = question()
        original = deepcopy(source)
        turn = wire(source)
        self.assertEqual(set(turn), {"instructions", "input", "schema"})
        self.assertEqual(turn["input"], {k: v for k, v in source.items() if k != "answer"})
        schema = turn["schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), set(CONCERN))
        self.assertEqual(schema["properties"]["feature"]["enum"], [None, *sorted(source["label_centers_percent"])])
        self.assertTrue(ContractValidator(schema).is_valid(CONCERN))
        turn["input"]["label_centers_percent"]["Bend"][0] = 0
        schema["properties"]["verdict"]["enum"].append("approve")
        self.assertEqual(source, original)
        self.assertEqual(wire(source), wire(original))
        self.assertNotIn("approve", wire(source)["schema"]["properties"]["verdict"]["enum"])

    def test_metadata_and_off_sheet_names_refused_before_transport(self):
        request = question()
        choices = request["answer"]
        for change in (dict(id="foreign"), dict(seed="private"), dict(sheet=True), dict(sheet=2),
                       dict(task=" "), dict(coordinates="other"), dict(answer=choices | {"target": "East Bend"}),
                       dict(answer=choices | {"feature": ["Elsewhere"]}), dict(label_centers_percent=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                wire(request | change)

    def test_every_center_must_be_an_unambiguous_percentage(self):
        for point in (None, [1], [True, 2], ["x", 0], [-1, 2], [3, 101], [float("nan"), 1]):
            request = question()
            request["label_centers_percent"]["Bend"] = point
            with self.subTest(point=point), self.assertRaises(ValueError):
                wire(request)
        request = question()
        request["label_centers_percent"]["bend"] = [25, 12]
        request["answer"]["feature"] = sorted(request["label_centers_percent"])
        with self.assertRaises(ValueError):
            wire(request)

    def test_decode_exact_stop_without_redirecting_on_partial_name(self):
        request = question()
        self.assertEqual(decode(CONCERN, request), dict(verdict="concern", feature="East Bend", kind="stream"))
        for change in (dict(feature="Bend"), dict(feature="east bend"), dict(observation="Behind Pine Arch."),
                       dict(uncertainty="Maybe Fox Spring."), dict(kind="lake"), dict(feature=None), dict(kind=None)):
            with self.subTest(change=change):
                self.assertEqual(decode(CONCERN | change, request), INVALID)

    def test_quoted_and_possessive_names_keep_the_longest_stop(self):
        for text in ("'Pine Arch'", "Pine Arch's label", "‘Pine Arch’", "Pine Arch’s label"):
            with self.subTest(text=text):
                self.assertEqual(decode(CONCERN | dict(observation=text), question()), INVALID)
                same = text.replace("Pine Arch", "East Bend")
                self.assertEqual(decode(CONCERN | dict(observation=same), question())["feature"], "East Bend")

    def test_clear_and_abstain_need_null_targets_and_audit_text(self):
        for verdict in ("clear", "abstain"):
            output = dict(verdict=verdict, feature=None, kind=None)
            complete = dict(output, observation="The trail is visible.", uncertainty="Low contrast.")
            self.assertEqual(decode(complete, question()), output)
            for bad in (None, [], output, complete | {"extra": True}, complete | {"kind": "water"},
                        complete | {"feature": "East Bend"}, complete | {"observation": " "},
                        complete | {"uncertainty": "x" * 241}, complete | {"verdict": "approve"}):
                with self.subTest(verdict=verdict, bad=bad):
                    self.assertEqual(decode(bad, question()), INVALID)
