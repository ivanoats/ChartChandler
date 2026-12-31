"""The opt-in command under fake model metadata and a transport double. No inference."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from chart_chandler.agents import local_trials as trial, local_vision as vision
from chart_chandler.contracts import canonical, digest, digest_bytes, save

PIN = "a" * 64
RUNTIME = "b" * 64
MODEL = dict(provider="ollama", name="fixture:4b", revision=PIN)


class LocalTrials(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("chart_chandler.agents.models._local", side_effect=AssertionError("network call")))

    def test_nested_runtime_requires_same_weights_and_config(self):
        manifest = self.root / "manifests/registry.ollama.ai/library/fixture/4b"
        manifest.parent.mkdir(parents=True)
        raw = canonical(dict(config=dict(size=3), layers=[dict(mediaType="model", size=1)]))
        manifest.write_bytes(raw)
        self.assertEqual(vision.revision(MODEL["name"], self.root), (digest_bytes(raw),)*2)
        blob = self.root / "blobs" / ("sha256-" + digest_bytes(raw))
        blob.parent.mkdir()
        blob.write_bytes(raw)
        outer = json.loads(raw)
        outer["layers"].append(dict(mediaType="application/vnd.docker.distribution.manifest.v2+json",
                                    size=len(raw), digest="sha256:" + digest_bytes(raw)))
        manifest.write_bytes(canonical(outer))
        self.assertEqual(vision.revision(MODEL["name"], self.root), (digest(outer), digest_bytes(raw)))
        outer["layers"][0]["size"] = 2
        manifest.write_bytes(canonical(outer))
        with self.assertRaises(ValueError):
            vision.revision(MODEL["name"], self.root)
        for name in ("remote:cloud:4b", "../outside:4b", "fixture:..", "fixture:/tmp"):
            with self.assertRaises(ValueError):
                vision.revision(name, self.root)

    @patch.object(trial, "revision", return_value=(PIN, RUNTIME))
    def test_confirmation_fails_before_any_calls(self, unused):
        directory = self.root / "study"
        result = trial.prepare(directory, MODEL["name"], 3)
        with self.assertRaises(ValueError):
            trial.run(directory, result["sha256"], "TEST DOUBLE")
        for pin, reviewer in ((PIN, "TEST DOUBLE"), (result["sha256"], "  ")):
            with self.assertRaises(ValueError):
                trial.run(directory, pin, reviewer, confirm=True)
        self.assertFalse((directory / "ledger").exists())
        altered = result["proposal"] | dict(max_cost_usd_per_job=3)
        save(directory / "proposal.json", altered)
        with self.assertRaises(ValueError):
            trial.run(directory, digest(altered), "TEST DOUBLE", confirm=True)
        save(directory / "proposal.json", result["proposal"])
        save(directory / "walk.mapspec.json", {})
        with self.assertRaises(ValueError):
            trial.run(directory, result["sha256"], "TEST DOUBLE", confirm=True)
        self.assertFalse((directory / "consent.json").exists())

    @patch.object(vision, "revision", return_value=(PIN, RUNTIME))
    def test_record_before_dispatch_and_limit_across_restarts(self, unused):
        prompt = dict(role="repair", instructions="Test", input={}, image_sha256=None,
                      schema=dict(properties=dict(action=dict(enum=["stop"]))))
        folder = self.root / "turns"
        mock = self.enterContext(patch.object(vision.Ollama, "answer", side_effect=TimeoutError))
        for attempt in range(3):
            model = vision.LocalVision(MODEL, {}, folder, 2, lambda: None)
            with self.assertRaises((TimeoutError, ValueError, FileExistsError)):
                model.answer(prompt | dict(input=dict(i=attempt)), None, 123)
        self.assertEqual(mock.call_count, 2)
        self.assertEqual(len(list(folder.glob("*.call"))), 2)
        with self.assertRaises(ValueError):
            model.answer(prompt, None, 123)
        self.assertEqual(mock.call_count, 2)

    @patch.object(vision, "revision", return_value=(PIN, RUNTIME))
    def test_sheet_evidence_and_reversible_choices(self, unused):
        image = BytesIO()
        Image.new("RGB", (1500, 2200)).save(image, "PNG")
        png = image.getvalue()
        request = dict(role="critic", instructions="Test", input=dict(stops=["start"]),
                       image_sha256=digest_bytes(png), schema=dict(properties=dict(
                           verdict={}, severity={}, feature=dict(enum=[None, "start"]))))
        model = vision.LocalVision(MODEL, {"start": "Trailhead"}, self.root / "calls", 8, lambda: None)
        reply = MODEL | dict(revision=RUNTIME)
        with patch.object(model.runtime, "answer", return_value=(reply, dict(finding="serious:start"))) as call:
            identity, result = model.answer(request, png, 20)
            self.assertEqual(identity["revision"], PIN)
            self.assertEqual(identity["runtime_sha256"], RUNTIME)
            self.assertEqual(result, dict(verdict="concern", severity="serious", feature="start"))
            wire, raster, _ = call.call_args.args
            self.assertEqual(wire["input"]["stop_names"], {"start": "Trailhead"})
            with Image.open(BytesIO(raster)) as reduced:
                self.assertEqual(max(reduced.size), 1280)
            self.assertEqual(vision._decode(request, wire, dict(finding="abstain"))["feature"], None)
            with self.assertRaises(ValueError):
                vision._decode(request, wire, dict(finding="serious:wrong"))
            with self.assertRaises(FileExistsError):
                model.answer(request, png, 50)
            self.assertEqual(call.call_count, 1)
            with self.assertRaises(ValueError):
                model.answer(request, b"changed PNG", 50)
            self.assertEqual(call.call_count, 1)

    @patch.object(trial, "revision", return_value=(PIN, RUNTIME))
    def test_schedule_scope_and_failed_slot_not_retried(self, unused):
        directory = self.root / "trial"
        pin = trial.prepare(directory, MODEL["name"], 1)["sha256"]
        with (patch.object(trial.Factory, "work", return_value={"state": "FAILED"}),
              patch.object(trial, "capture", side_effect=TimeoutError("interrupted")) as capture):
            trial.run(directory, pin, "TEST DOUBLE", confirm=True, limit=2)
            activity = trial.run(directory, pin, "TEST DOUBLE", confirm=True)
            self.assertEqual(len(activity), 4)
            self.assertEqual(capture.call_count, 2)
            self.assertEqual(sum(row["status"] == "capture-failed" for row in activity.values()), 2)
            self.assertEqual(trial.run(directory, pin, "TEST DOUBLE", confirm=True), activity)
            self.assertEqual(capture.call_count, 2)
            with self.assertRaises(ValueError):
                trial.run(directory, pin, "different", confirm=True)
            schedule = trial._read(directory / "schedule.json")
            schedule["slots"][1]["job"] = None
            save(directory / "schedule.json", schedule)
            with self.assertRaises(ValueError):
                trial.run(directory, pin, "TEST DOUBLE", confirm=True)
            self.assertEqual(capture.call_count, 2)

    @patch.object(vision, "revision", return_value=(PIN, RUNTIME))
    def test_revocation_or_changed_model_stops_before_dispatch(self, unused):
        def revoked():
            raise ValueError("No permission")

        request = dict(role="repair", image_sha256=None, input={}, instructions="Test",
                       schema=dict(properties=dict(action=dict(enum=["stop"]))))
        model = vision.LocalVision(MODEL, {}, self.root / "calls", 8, revoked)
        with self.assertRaisesRegex(ValueError, "No permission"):
            model.answer(request, None, 0)
        model.revision = "c"*64
        with self.assertRaisesRegex(ValueError, "revision"):
            model.answer(request, None, 0)
        self.assertFalse(list(model.folder.iterdir()))

    @patch.object(trial, "revision", return_value=(PIN, RUNTIME))
    @patch.object(vision, "revision", return_value=(PIN, RUNTIME))
    def test_partial_schedule_through_real_artifacts_with_transport_double(self, *_):
        from chart_chandler.agents.local_report import render

        def answer(wire, png, deadline):
            result = (dict(action="alternates", reason="Separate overlapping names") if not png else
                      dict(finding="abstain", location="Sheet", dimension="legibility_and_label_placement",
                           observation="<script>fake()</script>", remedy="Inspect", uncertainty="Synthetic double"))
            return MODEL | dict(revision=RUNTIME), result

        directory = self.root / "study"
        approved = trial.prepare(directory, MODEL["name"], 1)
        with patch.object(vision.Ollama, "answer", side_effect=answer) as calls:
            activity = trial.run(directory, approved["sha256"], "TEST DOUBLE", confirm=True, limit=2)
            self.assertEqual(calls.call_count, 3)
        ledger = directory / "ledger"
        report = trial.agent_screen.score(trial._read(directory / "schedule.json"), ledger, activity,
                                          proposal=approved["proposal"])
        self.assertEqual(report["paired"], 1)
        self.assertEqual(report["coverage"]["outcomes"], {"evaluated": 1, "abstained": 1, "not-enqueued": 2})
        page = render(report, directory)
        self.assertIn("Identical PDFs", page)
        self.assertIn("Incomplete pair", page)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
