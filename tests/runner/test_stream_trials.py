"""Exercise the fresh screen with a fake registry, no local model access."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.agents import local_report, local_trials, local_vision
from chart_chandler.agents.capture import _Pinned
from chart_chandler.contracts import canonical, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve


class StreamTrials(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("chart_chandler.agents.models._local", side_effect=AssertionError("network")))
        self.model = dict(provider="ollama", name="fixture:4b", revision="a"*64)

    def test_index_is_verified_and_only_selected_manifest_is_pinned(self):
        manifest = self.root / "manifests/registry.ollama.ai/library/fixture/4b"
        manifest.parent.mkdir(parents=True)
        blobs = self.root / "blobs"
        blobs.mkdir()

        def blob(value):
            pin = digest(value)
            raw = canonical(value)
            (blobs / ("sha256-" + pin)).write_bytes(raw)
            return dict(digest="sha256:" + pin, size=len(raw), mediaType=value["mediaType"])

        inner = dict(mediaType="application/vnd.docker.distribution.manifest.v2+json",
                     config=dict(size=3), layers=[dict(mediaType="tensor", size=1)])
        selected = blob(inner)
        index = dict(mediaType="application/vnd.ollama.manifest.list.v2+json", schemaVersion=2,
                     manifests=[dict(selected, digest="sha256:" + "f"*64), selected])

        def install(layers):
            outer = dict(inner, layers=layers)
            manifest.write_bytes(canonical(outer))
            return digest(outer)

        pin = install([*inner["layers"], blob(index), selected])
        self.assertEqual(local_vision.revision("fixture:4b", self.root), (pin, digest(inner)))
        for changed in ([dict(size=5), blob(index), selected],
                        [*inner["layers"], dict(blob(index), size=10), selected],
                        [*inner["layers"], blob(dict(index, manifests=index["manifests"][:1])), selected]):
            install(changed)
            with self.assertRaises(ValueError):
                local_vision.revision("fixture:4b", self.root)

    def test_opt_in_does_not_change_prior_drafts_or_other_media(self):
        answers = dict(geography={"source": "alder-fork"}, audience="Walk leaders",
                       purpose="Check tributaries", needs=["water", "paper"], page_budget=2)
        original, = drafts(propose(answers), version="0.2")
        chosen = dict(answers, stream_clearance=True)
        spec, = drafts(propose(chosen), version="0.2")
        self.assertNotIn("stream_clearance", resolve(original)["answers"])
        self.assertTrue(resolve(spec)["answers"]["stream_clearance"])
        self.assertNotEqual(spec["id"], original["id"])
        for change in [dict(lettering="compositor"), dict(crossing_insets=True), dict(paired_insets=True)]:
            result = propose(chosen | change)
            self.assertEqual(result["status"], "needs_input")
            self.assertTrue(any("Stream clearance" in question for question in result["questions"]))
        for change in [dict(stream_clearance=False), dict(medium="both"), dict(imprint="neutral"),
                       dict(needs=["paper"]), dict(stream_review=True), dict(geography={"source": "mica-pass"})]:
            self.assertEqual(propose(chosen | change)["status"], "needs_input")

    @patch.object(local_trials, "revision", return_value=("a"*64, "b"*64))
    def test_trial_selection_is_bound_to_proposal_and_consent(self, unused):
        folder = self.root / "fresh"
        fresh = local_trials.prepare(folder, "fixture:4b", 1, fresh=True)
        legacy = local_trials.prepare(self.root / "ordinary", "fixture:4b", 1)
        self.assertNotEqual(fresh["sha256"], legacy["sha256"])
        self.assertEqual(len(fresh["proposal"]["specs"]), 4)
        self.assertEqual(fresh["proposal"]["grounding"], "printed-names-1")
        with self.assertRaises(ValueError):
            local_trials._confirm(folder, legacy["sha256"], "TEST DOUBLE")
        with self.assertRaises(ValueError):
            local_trials._confirm(self.root / "ordinary", fresh["sha256"], "TEST DOUBLE")
        edited = dict(fresh["proposal"], grounding="changed")
        local_trials._write(folder / "proposal.json", edited)
        with self.assertRaises(ValueError):
            local_trials._confirm(folder, digest(edited), "TEST DOUBLE")
        self.assertFalse((folder / "consent.json").exists())

    def test_cannot_resume_with_a_different_grounding_mode(self):
        adapter = local_vision.LocalVision(self.model, {}, self.root, 8, lambda: None, grounded=True)
        pinned = _Pinned(adapter)
        with self.assertRaises(ValueError):
            pinned.resume(self.model)
        pinned.resume(dict(self.model, grounding="printed-names-1"))
        legacy = _Pinned(local_vision.LocalVision(self.model, {}, self.root, 8, lambda: None))
        with self.assertRaises(ValueError):
            legacy.resume(pinned.identity)

    @patch.object(local_trials, "revision", return_value=("a"*64, "b"*64))
    @patch.object(local_vision, "revision", return_value=("a"*64, "b"*64))
    def test_grounded_capture_and_scoring_of_a_partial_schedule(self, *_):
        folder = self.root / "stream"
        frozen = local_trials.prepare(folder, "fixture:4b", 1, fresh=True)
        observed = []

        def answer(wire, png, deadline):
            centers = wire["input"]["label_centers_percent"]
            self.assertTrue(png)
            self.assertNotIn("stops", wire["input"])
            observed.extend(centers)
            name = next(iter(centers))
            return dict(self.model, revision="b"*64), dict(
                finding="minor:stop:" + name, location=name, dimension="legibility_and_label_placement",
                observation="Check the printed name", remedy="Inspect", uncertainty="Test double")

        with patch.dict(os.environ), patch.object(local_vision.Ollama, "answer", side_effect=answer):
            for marker in ("CI", "GITHUB_ACTIONS"):
                os.environ.pop(marker, None)
            activity = local_trials.run(folder, frozen["sha256"], "TEST DOUBLE", confirm=True, limit=2)
        self.assertEqual(len(set(observed)), 8)
        self.assertEqual({v["status"] for v in activity.values()}, {"finished"})
        schedule = json.loads((folder / "schedule.json").read_bytes())
        report = local_trials.agent_screen.score(schedule, folder / "ledger", activity, proposal=frozen["proposal"])
        self.assertEqual(report["paired"], 1)
        self.assertEqual(report["coverage"]["measured"], 2)
        self.assertEqual(report["coverage"]["planned"], 8)
        html = local_report.render(report, folder)
        for label in ("Alder Fork", "Basalt Brook", "Stream visibility", "Feature identification", "Incomplete"):
            self.assertIn(label, html)
        self.assertNotIn("Juniper Wash", html)
