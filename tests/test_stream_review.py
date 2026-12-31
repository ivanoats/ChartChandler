"""Offline producer checks for the opt-in stream proof. Never edit A6 oracles."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from chart_chandler.agents.proof import proof
from chart_chandler.agents.streams import actions
from chart_chandler.contracts import digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.workflow import Factory

REQUEST = dict(purpose="Find stream crossings near bends", audience="Walk leaders",
               geography={"source": "copper-vale"}, page_budget=2, priority="detail",
               needs=["paper", "water", "large_type"])
CHOICES = ["stream_labels", "stream_rings", "crossing_clearance"]


class Adviser:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.requests = []

    def answer(self, request, png, deadline):
        self.requests.append(request)
        if request["role"] == "critic":
            if not png:
                raise AssertionError("Missing sheet")
            answer = dict(location="By a crossing", observation="Crowded lines", uncertainty="Moderate",
                          verdict="concern")
        else:
            answer = dict(action=next(self.responses), reason="Keep the stream visible")
        return {"provider": "test-double"}, answer


class StreamProof(TestCase):
    def test_scope_requires_its_own_draft(self):
        standard, = drafts(propose(REQUEST))
        review, = drafts(propose(dict(REQUEST, stream_review=True)))
        self.assertNotEqual(digest(standard), digest(review))
        self.assertTrue(resolve(review)["answers"]["stream_review"])
        with self.assertRaises(ValueError):
            resolve(dict(standard, restrictions=review["restrictions"]))
        for change in (dict(imprint="neutral"), dict(medium="both"), dict(needs=["paper"]),
                       dict(layout="overview"), dict(needs=["water", "monochrome"]), dict(stream_review="true")):
            self.assertEqual(propose({**REQUEST, "stream_review": True, **change})["status"], "needs_input")

    def test_matching_evidence_and_concern_required(self):
        finding = dict(sheet=1, verdict="concern")
        mask = dict(sheet=1, labels_over_stream=1, crossings=[])
        self.assertEqual(actions([mask], [finding], CHOICES, "leaders"), CHOICES[:2])
        for change in (dict(sheet=2), dict(verdict="abstain"), dict(verdict="clear")):
            self.assertFalse(actions([mask], [{**finding, **change}], CHOICES, "leaders"))
        self.assertFalse(actions([dict(mask, labels_over_stream=0)], [finding], CHOICES, "leaders"))
        near = dict(sheet=1, labels_over_stream=0, crossings=[dict(near_stop=True, stream_ink=False)])
        self.assertEqual(actions([near], [finding], CHOICES, "leaders"), ["stream_rings"])
        self.assertEqual(actions([near], [finding], CHOICES, "stream_rings"), ["crossing_clearance"])
        self.assertFalse(actions([near], [finding], CHOICES, "crossing_clearance"))

    @skipUnless(os.environ.get("CHART_CHANDLER_NATIVE"), "Uses native atlas fonts")
    def test_passing_machine_report_can_trigger_bounded_stream_revision(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        spec, = drafts(propose(dict(REQUEST, stream_review=True)))
        factory = Factory(base / "registry")
        entry = factory.store.create(spec)
        approval = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · stream proof")
        critic = Adviser()
        producer = Adviser("stream_rings", "crossing_clearance")
        output = base / "proof"
        result = proof(factory, approval["id"], producer, critic, output)
        self.assertEqual(result["status"], "needs_human_review")
        attempts = result["attempts"]
        self.assertEqual([a["placement"] for a in attempts], ["leaders", "stream_rings", "crossing_clearance"])
        self.assertEqual(len(critic.requests), 6)
        for turn in critic.requests:
            self.assertEqual(set(turn["input"]), {"sheet", "purpose", "audience"})
        self.assertEqual(producer.requests[0]["input"]["findings"], attempts[0]["findings"])
        self.assertEqual(producer.requests[1]["input"]["available"], ["crossing_clearance", "stop"])
        self.assertGreater(attempts[0]["streams"][0]["covered_mm"], 25)
        self.assertTrue(any(c["near_stop"] and not c["stream_ink"]
                            for c in attempts[0]["streams"][1]["crossings"]))
        for i, attempt in enumerate(attempts):
            directory = output / f"attempt-{i}"
            qa = json.loads((directory / "qa.json").read_bytes())
            self.assertFalse(qa["accepted"])
            self.assertEqual({c["id"] for c in qa["checks"] if c["verdict"] != "pass"}, {"VIS-01", "RUN-01"})
            self.assertEqual((directory / "render/atlas.json").read_bytes(),
                             (output / "attempt-0/render/atlas.json").read_bytes())
            if i:
                for sheet in attempt["streams"]:
                    self.assertEqual(sheet["labels_over_stream"], 0)
                    self.assertEqual(sheet["covered_mm"], 0)
                    self.assertTrue(sheet["crossings"])
                    self.assertTrue(all(c["stream_ink"] for c in sheet["crossings"]))
