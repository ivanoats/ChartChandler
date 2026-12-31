"""Combined clearance is an explicit part of a reviewed synthetic print draft."""
from copy import deepcopy
from unittest import TestCase

from chart_chandler.contracts import validate
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve


class RoadClearance(TestCase):
    def setUp(self):
        self.request = dict(audience="Day hikers", purpose="Trace streams and roads near marked stops.",
                            geography={"source": "alder-fork"}, needs=["paper", "water"], page_budget=2)

    def test_combined_option_requires_valid_stream_request(self):
        road_only = dict(self.request, road_clearance=True)
        with self.assertRaises(ValueError):
            validate("intake/requirements", road_only)
        self.assertIn("Road clearance", propose(road_only)["questions"][0])
        both = dict(road_only, stream_clearance=True)
        for change in (dict(road_clearance=False), dict(road_clearance=1), dict(stream_clearance=False),
                       dict(medium="both"), dict(needs=["paper"]), dict(needs=["interactive", "water"]),
                       dict(imprint="neutral"), dict(geography={"source": "reed-fen"}),
                       dict(stream_review=True), dict(crossing_insets=True)):
            with self.subTest(change=change):
                result = propose(both | change)
                self.assertEqual(result["status"], "needs_input")
                self.assertIsNone(result["design"])
                with self.assertRaises(ValueError):
                    drafts(result)

    def test_option_changes_identity_only_when_selected(self):
        streams = dict(self.request, stream_clearance=True)
        combined = dict(streams, road_clearance=True)
        initial, prior, revised = map(propose, (self.request, streams, combined))
        for field in ("scale", "pages", "label_pt", "palette", "source_sha256", "frame_pt"):
            self.assertEqual(prior["design"][field], revised["design"][field])
        for version in ("0.1", "0.2"):
            specs = [drafts(item, version=version)[0] for item in (initial, prior, revised)]
            self.assertEqual(len({spec["id"] for spec in specs}), 3)
            self.assertNotIn("road_clearance", resolve(specs[1])["answers"])
            self.assertEqual(resolve(specs[2]), revised)
            self.assertIn("clear of roads", specs[2]["medium_rationale"])
        changed = deepcopy(specs[2])
        del changed["reviewed_proposal"]["answers"]["road_clearance"]
        with self.assertRaises(ValueError):
            resolve(changed)
        with self.assertRaises(ValueError):
            drafts(prior | dict(answers=combined))
