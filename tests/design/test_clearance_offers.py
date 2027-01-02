"""Clearance is part of the reader request and the approval, never an implicit edit."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import resolve


class ClearanceOffers(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.brief = json.loads((ROOT / "examples/agents/crossings.json").read_bytes())

    def offer(self, **changes):
        return design.offer(propose(self.brief | changes), self.folder, explore=True)

    def test_every_edition_retains_the_request_and_the_repair_boundary(self):
        ordinary = self.offer()
        streams = self.offer(stream_clearance=True)
        both = self.offer(stream_clearance=True, road_clearance=True)
        self.assertEqual(len({o["turn"]["request_sha256"] for o in (ordinary, streams, both)}), 3)
        for plain, one, two in zip(ordinary["options"], streams["options"], both["options"], strict=True):
            self.assertNotIn("clearance", plain["treatment"])
            self.assertEqual(len({o["spec_sha256"] for o in (plain, one, two)}), 3)
            for option, target in ((one, "streams"), (two, "roads-and-streams")):
                self.assertLessEqual(len(option["spec"]["medium_rationale"]), 1024)
                plan = resolve(option["spec"])
                answers = plan["answers"]
                self.assertIs(answers["stream_clearance"], True)
                self.assertEqual(answers.get("road_clearance", False), target == "roads-and-streams")
                self.assertEqual(answers["lettering"], "classic")
                self.assertEqual(option["treatment"]["clearance"], target)
                self.assertNotIn("stream_clearance", option["proposed_additions"])
                self.assertEqual(plan["design"]["pages"], propose(self.brief)["design"]["pages"])
                self.assertEqual(option["repair"], {"moves": ["alternates", "leaders"], "attempts": 2})
                for key in ("palette", "edition", "inks", "stop_type_pt", "stop_symbol", "composition"):
                    self.assertEqual(plain["treatment"][key], option["treatment"][key])
                self.assertEqual(plain["spec"]["layers"], option["spec"]["layers"])
        pin = both["options"][0]["spec_sha256"]
        self.assertEqual(design.binding(both, pin), digest(both))
        with self.assertRaises(ValueError):
            design.binding(streams, pin)
        altered = deepcopy(both)
        altered["options"][1]["treatment"]["clearance"] = "streams"
        with self.assertRaisesRegex(ValueError, "changed"):
            design.binding(altered, pin)

    def test_only_complete_press_recipes_can_combine_with_clearance(self):
        offer = self.offer(stream_clearance=True, road_clearance=True)
        settings = offer["options"][0]["proposed_additions"]
        request = offer["confirmed_answers"] | settings
        self.assertEqual(propose(request)["status"], "proposed")
        for change in (dict(pipeline="reportlab"), dict(lettering="compositor"), dict(preparation="survey"),
                       dict(rasterizer="poppler"), dict(geography={"source": "alder-fork"}),
                       dict(needs=["paper"]), dict(medium="both"), dict(stream_review=True)):
            with self.subTest(change=change):
                self.assertEqual(propose(request | change)["status"], "needs_input")
        for key in ("imprint", "pipeline", "preparation", "lettering", "rasterizer"):
            with self.subTest(isolated=key):
                incomplete = propose(offer["confirmed_answers"] | {key: settings[key]})
                self.assertEqual(incomplete["status"], "needs_input")
                self.assertTrue(any("Stream clearance" in q for q in incomplete["questions"]))
        for key in settings:
            with self.subTest(omit=key):
                partial = {k: v for k, v in request.items() if k != key}
                self.assertEqual(propose(partial)["status"], "needs_input")

    def test_woodland_brief_keeps_required_large_type_on_both_sources(self):
        self.brief = json.loads((ROOT / "examples/agents/woodland.json").read_bytes())
        self.brief["needs"].append("water")
        for source in ("juniper-wash", "copper-vale"):
            record = self.offer(geography={"source": source}, road_clearance=True, stream_clearance=True)
            self.assertEqual(len(record["options"]), 3)
            for choice in record["options"]:
                self.assertLessEqual(len(choice["spec"]["medium_rationale"]), 1024)
                self.assertEqual(choice["treatment"]["stop_type_pt"], 14)
                self.assertEqual(choice["omissions"], [])
                self.assertEqual(resolve(choice["spec"])["answers"]["needs"], self.brief["needs"])
