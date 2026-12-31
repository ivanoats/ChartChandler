"""Synthetic print capture and replay with in-process doubles only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import agent_records
from chart_chandler.agents.answers import Replay, Saved
from chart_chandler.agents.capture import capture
from chart_chandler.agents.job import Team
from chart_chandler.contracts import ROOT, digest
from chart_chandler.workflow import Factory
from tests.runner.test_agent_jobs import IDENTITY, approve


class Double:
    name = "synthetic-vision:v1"
    provider = "test"
    revision = "e"*64
    cost_usd = 0

    def __init__(self):
        self.calls = []
        self.script = json.loads((ROOT / "examples/agents/visual.json").read_bytes())

    def answer(self, request, png, deadline):
        self.calls.append(digest(request))
        identity = dict(provider=self.provider, name=self.name, revision=self.revision,
                        options=dict(temperature=0), payload_sha256=digest(request))
        return identity, self.script[request["role"]].pop(0)


class CaptureTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.output = root / "answers"
        self.factory = Factory(root / "runs")
        self.approval = approve(self.factory)
        self.grant = self.factory.approve_agents(self.approval["id"], IDENTITY, visual=True,
                                                  critic=Double.name, repair=Double.name)
        self.model = Double()

    def collect(self):
        return capture(self.factory, self.grant["id"], self.output, self.model)

    def test_resume_from_first_durable_answer_then_replay_with_no_adapter_access(self):
        save = Saved._save

        def interrupt(*args):
            save(*args)
            raise SystemExit

        with patch.object(Saved, "_save", interrupt), self.assertRaises(SystemExit):
            self.collect()
        self.assertEqual(len(self.model.calls), 1)
        first = self.output / f"{self.model.calls[0]}.json"
        raw = first.read_bytes()
        self.assertNotIn(self.grant["id"].encode(), raw)
        self.assertEqual(json.loads(raw)["model"]["options"], dict(temperature=0))
        # Different weights cannot silently reuse a prior answer or continue the run.
        self.model.revision = "b"*64
        with self.assertRaisesRegex(ValueError, "identity changed"):
            self.collect()
        self.assertEqual(len(self.model.calls), 1)
        self.model.revision = Double.revision
        self.assertEqual(self.collect(), dict(provider="test", name=Double.name, revision=Double.revision,
                                              answers=6, cost_usd=0))
        self.assertEqual(first.read_bytes(), raw)
        self.assertEqual(len(self.model.calls), len(set(self.model.calls)))
        self.assertEqual({p.name for p in self.output.iterdir()}, {key+".json" for key in self.model.calls})
        replay = Replay(self.output)
        job = self.factory.enqueue(self.grant["id"])
        status = self.factory.work(job, Team(replay, replay))
        self.assertEqual(status["state"], "BLOCKED")
        self.assertEqual(status["repairs"], dict(render=2))
        self.assertEqual(agent_records.summary(self.factory, job)["best_attempt"], 2)
        self.assertEqual(len(self.model.calls), 6)

    def test_invalid_grants_and_unapproved_or_metered_models_never_dispatch(self):
        mixed = self.factory.approve_agents(self.approval["id"], IDENTITY, visual=True,
                                             critic=Double.name, repair="other")
        for record in (mixed, self.approval):
            with self.assertRaisesRegex(ValueError, "visual grant"):
                capture(self.factory, record["id"], self.output, self.model)
        for field, value in (("cost_usd", 1), ("cost_usd", False), ("cost_usd", None), ("name", "other"),
                             ("provider", ""), ("revision", None), ("revision", "not-pinned")):
            with self.subTest(field=field, value=value), patch.object(self.model, field, value), self.assertRaises(ValueError):
                self.collect()
        with self.factory.store.connect() as db:
            db.execute("DELETE FROM approval_contracts WHERE approval_id=?", (self.approval["id"],))
        with self.assertRaisesRegex(ValueError, "invalid visual approval"):
            self.collect()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.model.calls)

    def test_non_synthetic_input_cannot_reach_the_adapter(self):
        entry = self.factory.store.get(self.approval["draft_id"])
        entry["spec"]["synthetic"] = False
        with (patch.object(self.factory.store, "get", return_value=entry),
              patch.object(self.factory.authority, "verify_agents", return_value=True),
              self.assertRaisesRegex(ValueError, "invalid visual approval")):
            self.collect()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.model.calls)

    def test_mismatched_reply_cannot_seed_a_replay(self):
        with patch.object(self.model, "answer", return_value=(
            dict(provider=Double.provider, name=Double.name, revision="a"*64),
            dict(action="stop", reason="Untrusted reply")
        )), self.assertRaisesRegex(ValueError, "identity changed"):
            self.collect()
        self.assertFalse(list(self.output.iterdir()))

    def test_revocation_between_calls_stops_capture(self):
        answer = self.model.answer

        def withdraw(*args):
            response = answer(*args)
            with self.factory.store.connect() as db:
                db.execute("DELETE FROM approval_contracts WHERE approval_id=?", (self.grant["id"],))
            return response

        with patch.object(self.model, "answer", side_effect=withdraw), self.assertRaisesRegex(ValueError, "visual approval"):
            self.collect()
        self.assertEqual(len(self.model.calls), 1)
