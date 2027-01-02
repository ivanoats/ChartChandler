"""Preflight the press design options without approving a draft or printing a map."""
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import digest
from chart_chandler.design import alternatives
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import resolve


def brief(**changes):
    return propose(dict(geography=dict(source="juniper-wash"), audience="Walk leaders",
                        purpose="Trace the trail at stream crossings.", needs=["water", "paper"],
                        page_budget=2, medium="print") | changes)


class Alternatives(TestCase):
    def test_rank_follows_reader_task_and_reference_colors(self):
        water = alternatives.candidates(brief())
        trees = alternatives.candidates(brief(purpose="Follow the edge of the woods.",
                                               needs=["paper", "water", "woodland"]))
        self.assertEqual(list(water), ["field", "classic", "transit"])
        self.assertEqual(list(trees), ["alpine", "field", "classic"])
        for options, pair in [(water, "route-stream"), (trees, "land-woodland")]:
            top, contrast, last = options.values()
            self.assertGreater(top["delta_e00"][pair], contrast["delta_e00"][pair])
            self.assertIn("lower separation", contrast["reasons"]["palette"])
            self.assertNotIn("lower separation", top["reasons"]["palette"])
            self.assertEqual(top["treatment"]["stop_type_pt"], 11)
            self.assertEqual(last["treatment"]["stop_type_pt"], 14)
            self.assertIn("large_type", last["proposed_additions"]["needs"])
        self.assertEqual(water["field"]["treatment"]["stop_symbol"], "diamond")
        self.assertEqual(trees["alpine"]["treatment"]["stop_symbol"], "round")
        self.assertIn("stream contact", water["field"]["reasons"]["labels"])

    def test_large_print_is_a_proposal_unless_requested(self):
        proposal = brief(audience="Two walkers sharing one map.")
        before = digest(proposal)
        options = alternatives.candidates(proposal)
        self.assertEqual(options["field"]["treatment"]["stop_type_pt"], 14)
        self.assertEqual(options["classic"]["treatment"]["stop_type_pt"], 11)
        self.assertIn("suggestion", options["field"]["reasons"]["type"])
        self.assertEqual(digest(proposal), before)
        self.assertNotIn("large_type", proposal["answers"]["needs"])

    def test_wayfinding_alternative_changes_the_key_position(self):
        options = alternatives.candidates(brief(needs=["paper", "orientation"]))
        self.assertEqual(options["transit"]["treatment"]["composition"], "frieze")
        self.assertEqual(options["field"]["treatment"]["composition"], "folio")

    def test_required_large_type_and_monochrome_survive_the_whole_offer(self):
        proposal = brief(geography=dict(source="copper-vale"),
                         needs=["paper", "large_type", "monochrome", "woodland"])
        options = alternatives.candidates(proposal)
        self.assertEqual(len(options), 3)
        self.assertEqual(len({row["spec_sha256"] for row in options.values()}), 3)
        for option in options.values():
            trial = resolve(option["spec"])
            self.assertEqual(option["spec_sha256"], digest(option["spec"]))
            self.assertEqual(trial["design"]["pages"], proposal["design"]["pages"])
            self.assertEqual(trial["answers"], proposal["answers"] | option["proposed_additions"])
            self.assertNotIn("needs", option["proposed_additions"])
            self.assertNotIn("suggestion", option["reasons"]["type"])
            self.assertEqual(option["treatment"]["palette"], "atlas-ink-v1")
            self.assertEqual(option["treatment"]["stop_type_pt"], 14)
            self.assertEqual(option["repair"], dict(moves=["alternates", "leaders"], attempts=2))

    def test_composition_sets_title_caps_in_landscape_as_well_as_portrait(self):
        overview = alternatives.candidates(brief(layout="overview", page_budget=1))
        self.assertEqual(overview["classic"]["treatment"]["title_pt"], 30)
        self.assertEqual(overview["field"]["treatment"]["title_pt"], 21)
        portrait = alternatives.candidates(brief(layout="series", needs=["woodland", "paper"]))
        self.assertAlmostEqual(portrait["alpine"]["treatment"]["title_pt"], 25.32)

    def test_refuse_mismatched_proposals_and_do_not_drop_incompatible_requests(self):
        changed = brief()
        changed["design"]["pages"][0]["scale"] = 12
        for plan in (changed, brief(medium="both"), brief(imprint="neutral"), brief(stream_clearance=True),
                     brief(geography=dict(source="reed-fen"))):
            with self.subTest(plan=plan["answers"]), self.assertRaises(ValueError):
                alternatives.candidates(plan)

    def test_only_an_affirmative_crossing_cue_breaks_a_tie_for_water(self):
        for purpose, first in (("Look for woods and CROSSINGS.", "field"),
                               ("Find woodland, no crossings.", "alpine"),
                               ("Read woodland labels at Crossington.", "alpine")):
            with self.subTest(purpose=purpose):
                plan = brief(purpose=purpose, needs=["paper", "water", "woodland"])
                self.assertEqual(next(iter(alternatives.candidates(plan))), first)

    def test_check_eligibility_and_refuse_stream_review(self):
        with patch.object(alternatives, "eligible", return_value=False), self.assertRaises(ValueError):
            alternatives.candidates(brief())
        detached = brief(stream_review=True)
        self.assertEqual(detached["status"], "proposed")
        with self.assertRaisesRegex(ValueError, "standard print-only"):
            alternatives.candidates(detached)

    def test_scope_drift_aborts_even_after_a_qualified_trial(self):
        plan = brief()
        for key in ("pages", "page_count", "scale", "frame_pt"):
            def drift(answers, field=key):
                trial = propose(answers)
                if answers["inks"] == "alternative":
                    trial["design"][field] = None
                return trial

            with (self.subTest(key=key), patch.object(alternatives, "propose", side_effect=drift),
                  self.assertRaisesRegex(ValueError, "scope")):
                alternatives.candidates(plan)

    def test_partial_planning_failure_is_recorded_without_masking_unexpected_errors(self):
        def blocked(answers):
            if answers["edition"] == "classic" and answers["inks"] == "alternative":
                return dict(status="blocked", questions=["Needs another page."])
            return propose(answers)

        plan, rejected = brief(), []
        with patch.object(alternatives, "propose", side_effect=blocked):
            available = alternatives.candidates(plan, rejections=rejected)
        self.assertEqual(available["classic"]["treatment"]["inks"], "standard")
        self.assertNotIn("lower separation", available["classic"]["reasons"]["palette"])
        self.assertEqual(rejected, [dict(edition="classic", inks="alternative",
                                         check="planning", reason="Needs another page.")])
        with (patch.object(alternatives, "_distances", side_effect=ValueError("unexpected")),
              self.assertRaisesRegex(ValueError, "unexpected")):
            alternatives.candidates(plan, rejections=rejected)

    def test_low_color_separation_and_oversized_labels_are_refused(self):
        plan = brief()
        for check, failure in (("color", patch.object(alternatives, "delta_e00", return_value=.1)),
                               ("type", patch.object(alternatives.Font, "text_length", return_value=800))):
            rejected = []
            with self.subTest(check=check), failure, self.assertRaisesRegex(ValueError, "color and layout"):
                alternatives.candidates(plan, rejections=rejected)
            self.assertEqual([(r["edition"], r["inks"], r["check"]) for r in rejected],
                             [(e, i, check) for e in ("field", "classic", "transit")
                              for i in ("standard", "alternative")])
            self.assertTrue(all(row["reason"] for row in rejected))
