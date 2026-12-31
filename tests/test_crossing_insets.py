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
