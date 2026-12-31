"""Producer-side checks for the synthetic inset experiment."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest import TestCase, skipUnless

from chart_chandler.agents import insets, streams
from chart_chandler.agents.proof import proof
from chart_chandler.contracts import digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.renderers.print import crossings
from chart_chandler.workflow import Factory

REQUEST = dict(purpose="Trace stream crossings near bends", audience="Walk leaders",
               geography={"source": "copper-vale"}, page_budget=2, priority="detail",
               needs=["paper", "water", "large_type"], stream_review=True, crossing_insets=True)
WEST = dict(crossing="1", zoom=5, front="stream", framing="north")
PINE = dict(crossing="2", zoom=8, front="stream", framing="south")


class Replies:
    def __init__(self, *choices):
        self.choices = iter(choices)
        self.requests = []

    def answer(self, request, png, deadline):
        self.requests.append(request)
        if request["role"] == "critic":
            if not png:
                raise AssertionError("Missing image")
            response = dict(verdict="concern", location="At the crossing", observation="Crowded bend",
                            uncertainty="Moderate")
        else:
            response = dict(sheets=next(self.choices), reason="Give the bend more space")
        return dict(provider="test-double"), response


class CrossingDetails(TestCase):
    def test_new_scope_is_bound_to_approval(self):
        previous = REQUEST.copy()
        del previous["crossing_insets"]
        old, = drafts(propose(previous))
        spec, = drafts(propose(REQUEST))
        self.assertNotEqual(digest(old), digest(spec))
        with self.assertRaises(ValueError):
            resolve(dict(old, restrictions=spec["restrictions"]))
        for key in ("stream_review", "crossing_insets"):
            self.assertEqual(propose({**REQUEST, key: "true"})["status"], "needs_input")
        for changes in [dict(geography=dict(source="juniper-wash")), dict(needs=["paper", "water"]),
                        dict(page_budget=3), dict(medium="web")]:
            self.assertEqual(propose({**REQUEST, **changes})["status"], "needs_input")

    def test_only_measured_and_flagged_crossings(self):
        crossing = dict(id="1", near_stop=False, shallow=True)
        attempt = dict(insets={}, findings=[dict(sheet=1, verdict="concern"), dict(sheet=2, verdict="abstain")],
                       streams=[dict(sheet=i, crossings=[crossing, dict(crossing, id="2", shallow=False)])
                                for i in (1, 2)])
        self.assertEqual(insets.options(attempt), {"1": {"1": crossing}})
        for change in (dict(zoom=20), dict(front="road"), dict(crossing="2"), dict(x=200), dict(framing="west")):
            with self.assertRaisesRegex(ValueError, "Invalid repair"):
                insets.design(Replies({"1": dict(WEST, **change)}), {}, attempt, [], monotonic()+30, {})
        with self.assertRaises(ValueError):
            crossings.resolve(None, dict(WEST, zoom=5.5))

    @skipUnless(os.environ.get("CHART_CHANDLER_NATIVE"), "Uses native atlas fonts")
    def test_render_check_revise_and_preserve_other_sheet(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        factory = Factory(root / "registry")
        proposal = propose(REQUEST)
        spec, = drafts(proposal)
        entry = factory.store.create(spec)
        receipt = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · inset trial")
        critic = Replies()
        producer = Replies({"1": WEST, "2": PINE}, {"1": dict(WEST, zoom=4, front="route"), "2": None})
        result = proof(factory, receipt["id"], producer, critic, root / "proof")
        self.assertEqual(result["status"], "needs_human_review")
        base, first, final = result["attempts"]
        self.assertEqual(base["insets"], {})
        self.assertEqual(final["insets"]["2"], PINE)
        self.assertEqual(final["insets"]["1"]["zoom"], 4)
        self.assertEqual(len(critic.requests), 6)
        for request in critic.requests:
            self.assertEqual(set(request["input"]), {"audience", "purpose", "sheet"})
        self.assertEqual(producer.requests[1]["input"]["findings"], first["findings"])
        for i, attempt in enumerate(result["attempts"]):
            stage = root / "proof" / f"attempt-{i}"
            qa = json.loads((stage / "qa.json").read_bytes())
            self.assertFalse(qa["accepted"])
            self.assertEqual({c["id"] for c in qa["checks"] if c["verdict"] != "pass"}, {"RUN-01", "VIS-01"})
            for sheet in attempt["streams"]:
                self.assertEqual(sheet["covered_mm"], 0)
                self.assertTrue(all(c["stream_ink"] for c in sheet["crossings"]))
                if i:
                    self.assertLess(max(sheet["detail_error_pt"].values()), .03)
        self.assertEqual(critic.requests[3]["image_sha256"], critic.requests[5]["image_sha256"])
        self.assertNotEqual(critic.requests[2]["image_sha256"], critic.requests[4]["image_sha256"])
        with self.assertRaisesRegex(ValueError, "scale label"):
            streams.measure(stage / "render", proposal, first["insets"])


class PairedDetails(TestCase):
    def test_crowded_approach_beyond_local_crossing(self):
        from shapely.geometry import LineString, MultiLineString, Point

        origin = Point(0, 0)
        trail = LineString([(-32, 0), (32, 0)])
        clear = LineString([(0, -30), (0, 30)])
        nearby = LineString([(7, 2), (19, 2)])
        for other in (clear, MultiLineString([clear, nearby]),
                      LineString([(0, -10), (0, 0), (0, 5), (10, 5), (12, 3), (14, 3), (15, 6)])):
            self.assertFalse(crossings.approach(origin, trail, other)["crowded"])
        stream = LineString([(0, -10), (0, 0), (0, 6), (9, 6), (11, 3), (19, 3)])
        reach = crossings.approach(origin, trail, stream)
        self.assertTrue(reach["crowded"])
        self.assertGreater(reach["length_pt"], 8)
        self.assertGreaterEqual(reach["bounds_pt"][0], 8)
        self.assertNotIn(8, crossings.frames(reach).get("center", []))

    def test_pair_scope_and_retained_designs(self):
        self.assertEqual(propose(dict(REQUEST, paired_insets=False))["status"], "needs_input")
        previous, = drafts(propose(REQUEST))
        paired, = drafts(propose(dict(REQUEST, paired_insets=True)))
        self.assertNotEqual(digest(previous), digest(paired))
        with self.assertRaises(ValueError):
            resolve(dict(previous, restrictions=paired["restrictions"]))
        baseline = crossings.prior_details()
        pine = baseline["2"]
        for wrong in ([pine, pine], [PINE, WEST], [pine, WEST, WEST], [pine]):
            with self.assertRaises(ValueError):
                crossings.validate_pair({**baseline, "2": wrong})

    def test_unflagged_or_unmeasured_second_crossing_is_excluded(self):
        reach = dict(crowded=True, bounds_pt=[-14, 6, -8, 12])
        attempt = dict(paired=True, insets=crossings.prior_details(),
                       findings=[dict(sheet=1, verdict="concern"), dict(sheet=2, verdict="clear")],
                       streams=[dict(sheet=i, crossings=[dict(id="2", approach=reach),
                                                        dict(id="3", approach=reach)]) for i in (1, 2)])
        self.assertEqual(insets.options(attempt), {})
        attempt["findings"][1]["verdict"] = "concern"
        self.assertEqual(list(insets.options(attempt)["2"]), ["3"])
        with self.assertRaisesRegex(ValueError, "Invalid repair"):
            insets.design(Replies({"2": dict(PINE, crossing="3")}), {}, attempt, [], monotonic()+30, {})
        attempt["streams"][1]["crossings"][1]["approach"] = dict(crowded=False)
        self.assertEqual(insets.options(attempt), {})

    @skipUnless(os.environ.get("CHART_CHANDLER_NATIVE"), "Uses native atlas fonts")
    def test_gull_point_and_pine_flats_on_one_sheet(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        factory = Factory(root / "registry")
        proposal = propose(dict(REQUEST, paired_insets=True))
        spec, = drafts(proposal)
        entry = factory.store.create(spec)
        receipt = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · paired details")
        critic = Replies()
        second = dict(crossing="3", zoom=2.5, framing="southwest", front="stream")
        producer = Replies({"2": second}, {"2": None})
        result = proof(factory, receipt["id"], producer, critic, root / "proof")
        self.assertEqual(result["status"], "needs_human_review")
        base, revised = result["attempts"]
        self.assertEqual(base["insets"], crossings.prior_details())
        self.assertEqual(revised["insets"]["2"], [base["insets"]["2"], second])
        self.assertEqual(critic.requests[0]["image_sha256"], critic.requests[2]["image_sha256"])
        self.assertNotEqual(critic.requests[1]["image_sha256"], critic.requests[3]["image_sha256"])
        for request in critic.requests:
            self.assertEqual(set(request["input"]), {"sheet", "purpose", "audience"})
        choices = producer.requests[0]["input"]["candidates"]
        self.assertEqual(list(choices), ["2"])
        self.assertEqual(list(choices["2"]), ["3"])
        found = choices["2"]["3"]
        self.assertEqual(found["nearest"], "Gull Point")
        self.assertFalse(found["shallow"] or found["near_stop"])
        self.assertAlmostEqual(found["approach"]["length_pt"], 7.5, places=1)
        page = revised["streams"][1]
        self.assertEqual(len(page["detail_errors_pt"]), 2)
        for errors in page["detail_errors_pt"]:
            self.assertLess(max(errors.values()), .03)
        self.assertEqual(page["covered_mm"], 0)
        self.assertTrue(all(c["stream_ink"] for c in page["crossings"]))
        directory = root / "proof/attempt-1"
        qa = json.loads((directory / "qa.json").read_bytes())
        self.assertFalse(qa["accepted"])
        self.assertEqual({c["id"] for c in qa["checks"] if c["verdict"] != "pass"}, {"RUN-01", "VIS-01"})
        for wrong in (dict(second, zoom=2), dict(second, framing="south")):
            with self.assertRaises(ValueError):
                streams.measure(directory / "render", proposal, {"2": [base["insets"]["2"], wrong]})
