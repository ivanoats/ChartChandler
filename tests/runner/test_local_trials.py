"""The opt-in command under fake model metadata and a transport double. No inference."""
from io import BytesIO
import json
import os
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
        self.enterContext(patch.dict(os.environ))
        for marker in ("CI", "GITHUB_ACTIONS"):
            os.environ.pop(marker, None)
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("chart_chandler.agents.models._local", side_effect=AssertionError("network call")))

    @patch.object(trial, "revision", return_value=(PIN, RUNTIME))
    def test_ci_cannot_record_consent_or_start_a_trial(self, unused):
        directory = self.root / "trial"
        pin = trial.prepare(directory, MODEL["name"], 1)["sha256"]
        for marker in ("CI", "GITHUB_ACTIONS"):
            with patch.dict(os.environ, {marker: "true"}), self.assertRaisesRegex(ValueError, "disabled in CI"):
                trial.run(directory, pin, "TEST DOUBLE", confirm=True)
        self.assertFalse((directory / "consent.json").exists())
        self.assertFalse((directory / "ledger").exists())

    @patch.object(trial, "revision", return_value=(PIN, RUNTIME))
    @patch.object(trial, "_execute")
    def test_interrupt_after_each_enqueue_transaction(self, execute, unused):
        from chart_chandler.approval import Approvals
        from chart_chandler.store import DraftStore

        for cls, method in [(DraftStore, "create"), (Approvals, "approve"),
                            (Approvals, "approve_agents"), (trial.Factory, "enqueue")]:
            with self.subTest(method=method):
                directory = self.root / method
                pin = trial.prepare(directory, MODEL["name"], 1)["sha256"]
                def run():
                    trial.run(directory, pin, "TEST DOUBLE", confirm=True, limit=1)

                # Record the completed control so each failure targets the visual arm.
                run()
                job = trial._read(directory / "schedule.json")["slots"][0]["job"]
                save(directory / "activity.json", {job: dict(status="finished")})
                original = getattr(cls, method)

                def interrupt(*args, **kwargs):
                    original(*args, **kwargs)
                    raise KeyboardInterrupt()

                with patch.object(cls, method, interrupt), self.assertRaises(KeyboardInterrupt):
                    run()
                run()
                factory = trial.Factory(directory / "ledger")
                self.assertEqual([len(ids) for ids in trial._registry(factory)], [2, 3])
                slots = trial._read(directory / "schedule.json")["slots"]
                self.assertEqual({s["job"] for s in slots[:2]}, {r["id"] for r in factory.jobs.recent()})
                self.assertEqual(len(factory.jobs.recent()), 2)
                self.assertEqual(execute.call_args.args[2], slots[1])

    @patch.object(trial, "revision", return_value=(PIN, RUNTIME))
    @patch.object(trial, "_execute")
    def test_recovery_rejects_different_job_or_missing_intent(self, execute, unused):
        directory = self.root / "trial"
        pin = trial.prepare(directory, MODEL["name"], 1)["sha256"]
        original = trial.Factory.enqueue

        def interrupt(*args, **kwargs):
            original(*args, **kwargs)
            raise KeyboardInterrupt()

        def run():
            trial.run(directory, pin, "TEST DOUBLE", confirm=True, limit=1)

        with patch.object(trial.Factory, "enqueue", interrupt), self.assertRaises(KeyboardInterrupt):
            run()
        job = trial.Factory(directory / "ledger").jobs.recent()[0]["id"]
        save(directory / "ledger" / job / "approval.json", {})
        with self.assertRaisesRegex(ValueError, "Unexpected job"):
            run()
        (directory / "enqueue-00.json").unlink()
        with self.assertRaisesRegex(ValueError, "schedule disagree"):
            run()
        execute.assert_not_called()

    def visual_slot(self):
        self.enterContext(patch.object(trial, "revision", return_value=(PIN, RUNTIME)))
        directory = self.root / "trial"
        pin = trial.prepare(directory, MODEL["name"], 1)["sha256"]

        def run():
            return trial.run(directory, pin, "TEST DOUBLE", confirm=True, limit=1)

        with patch.object(trial.Factory, "work", return_value=dict(state="BLOCKED", outputs={"evaluate": "stub"})):
            run()
        return directory, run

    @patch.object(vision, "revision", return_value=(PIN, RUNTIME))
    def test_job_cancellation_during_capture_stops_next_call(self, unused):
        directory, run = self.visual_slot()
        prompt = dict(role="repair", image_sha256=None, input={}, instructions="Test",
                      schema=dict(properties=dict(action=dict(enum=["stop"]))))

        def cancel(factory, grant, answers, adapter):
            adapter.answer(prompt, None, 123)
            factory.jobs.cancel(trial._read(directory / "schedule.json")["slots"][1]["job"])
            adapter.answer(dict(prompt, input=dict(next=True)), None, 123)

        reply = (MODEL | dict(revision=RUNTIME), dict(action="stop"))
        with (patch.object(trial, "capture", side_effect=cancel),
              patch.object(vision.Ollama, "answer", return_value=reply) as calls):
            activity = run()
        job = trial._read(directory / "schedule.json")["slots"][1]["job"]
        calls.assert_called_once()
        self.assertEqual(len(list((directory / ("calls-" + job)).glob("*.call"))), 1)
        self.assertIn("cancelled", activity[job]["reason"])

    def test_active_lease_preserves_captured_slot_for_replay(self):
        directory, run = self.visual_slot()

        def claim(factory, grant, answers, adapter):
            job = trial._read(directory / "schedule.json")["slots"][1]["job"]
            with factory.jobs._transaction() as db:
                db.execute("UPDATE jobs SET lease='previous', expires=? WHERE id=?", (trial.time() + 30, job))

        with patch.object(trial, "capture", side_effect=claim) as capture:
            for _ in range(2):
                with self.assertRaisesRegex(trial.Busy, "already claimed"):
                    run()
            job = trial._read(directory / "schedule.json")["slots"][1]["job"]
            self.assertEqual(trial._read(directory / "activity.json")[job]["status"], "captured")
            with trial.Factory(directory / "ledger").jobs._transaction() as db:
                db.execute("UPDATE jobs SET expires=0 WHERE id=?", (job,))
            done = dict(state="BLOCKED", outputs={"evaluate": "stub"})
            with patch.object(trial.Factory, "work", return_value=done) as work:
                self.assertEqual(run()[job]["status"], "finished")
                self.assertEqual(work.call_args.args[0], job)
            capture.assert_called_once()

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
            self.assertEqual(model.answer(request, png, 50), (identity, result))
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
            a, b = schedule["slots"][:2]
            a["job"], b["job"] = b["job"], a["job"]
            save(directory / "schedule.json", schedule)
            with self.assertRaisesRegex(ValueError, "schedule disagree"):
                trial.run(directory, pin, "TEST DOUBLE", confirm=True)
            a["job"], b["job"] = b["job"], a["job"]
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
