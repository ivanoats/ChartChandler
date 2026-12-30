import json
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import ROOT, validate
from chart_chandler.intake import propose, revise


def example(name):
    return json.loads((ROOT / f"examples/intake/{name}.json").read_bytes())


class ProposalTests(TestCase):
    def test_no_registered_purpose_or_inferred_identity_required(self):
        with patch("chart_chandler.design.registry.briefs", side_effect=AssertionError):
            answers = example("workshop")
            plan = propose(answers)
            self.assertEqual(plan["design"], propose(revise(answers, {
                "audience": "A different reading group", "purpose": "Try a new task"
            }))["design"])
        answers["needs"].clear()
        self.assertTrue(plan["answers"]["needs"])
        self.assertEqual(len(plan["design"]["pages"]), 2)
        self.assertTrue(any("hatch" in line for line in plan["design"]["hierarchy"]))

    def test_minimal_concessions_for_an_impossible_request(self):
        answers = example("conflict")
        plan = propose(answers)
        self.assertEqual(plan["status"], "blocked")
        self.assertEqual(len(plan["questions"]), 2)
        self.assertIn("3 pages", plan["questions"][0])
        self.assertIn("1:40,000", plan["questions"][1])
        for change in (dict(page_budget=3), dict(max_denominator=40000)):
            self.assertEqual(propose(revise(answers, change))["status"], "proposed")
        too_wide = propose(dict(answers, min_width_m=12000, max_denominator=50000))
        self.assertEqual(len(too_wide["questions"]), 1)
        self.assertIn("9,525 m", too_wide["questions"][0])

    def test_missing_source_warning_and_priority(self):
        answers = example("district")
        plan = propose(answers)
        self.assertIn("rights", plan["next_steps"][0])
        self.assertEqual(plan["design"]["page_count"], 1)
        detailed = propose(dict(answers, priority="detail"))
        self.assertLess(detailed["design"]["scale"], plan["design"]["scale"])
        self.assertNotEqual(plan["answers_sha256"], detailed["answers_sha256"])

    def test_unknown_or_ambiguous_values_never_trigger_defaults(self):
        for answers in [None, [], 5, {}, *[dict(example("district"), **d) for d in [
            {"purpose":"TBD"}, {"needs":[{}]}, {"layout":[]}, {"page_budget":2.5},
            {"audience":"?"}, {"min_width_m":False}, {"geography":{"source":"file:///tmp/x"}},
        ]]]:
            with self.subTest(answers=answers):
                self.assertEqual(propose(answers)["status"], "needs_input")

    def test_output_schema_is_closed_and_discriminated(self):
        result = propose(example("workshop"))
        for changed in (dict(result, approval=True), dict(result, status="blocked"),
                        dict(result, design=None), dict(result, design=dict(result["design"], extra=True))):
            with self.assertRaises(ValueError):
                validate("intake/proposal", changed)
