"""Visual worker contracts on synthetic, real renders. No model access."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import agent_records, human_review, rubric_scores
from chart_chandler.agents.design import offer
from chart_chandler.agents.answers import Replay, Saved
from chart_chandler.agents.job import Team, rehearse
from chart_chandler.contracts import ROOT, digest, validate
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers.print.network import NetworkClearance
from chart_chandler.runner import AGENT_VERSION, VISUAL_VERSION, Blocked, _correction
from chart_chandler.workflow import Factory
from tests.runner.test_agent_jobs import IDENTITY, expire, grant


class VisualJobs(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.factory = Factory(self.base / "runs")
        requirements = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
        self.spec = drafts(propose(requirements), version="0.2")[0]
        entry = self.factory.store.create(self.spec)
        self.approval = self.factory.authority.approve(entry["id"], digest(self.spec), IDENTITY)
        self.script = json.loads((ROOT / "examples/agents/visual.json").read_bytes())
        self.answers = self.base / "answers"
        self.design = offer(propose(requirements), self.base / "design")
        self.models = dict(critic="scripted-critic", repair="scripted-repair")
        self.grant = self.factory.approve_agents(self.approval["id"], IDENTITY, **self.models,
                                                  visual=True, design=self.design)

    def expanded_grant(self, **changes):
        requirements = json.loads((ROOT / "examples/agents/crossings.json").read_bytes())
        record = offer(propose(requirements | changes), self.base / "expanded", explore=True)
        row = record["options"][0]
        entry = self.factory.store.create(row["spec"])
        approval = self.factory.authority.approve(entry["id"], row["spec_sha256"], IDENTITY)
        grant = self.factory.approve_agents(approval["id"], IDENTITY, **self.models, visual=True, design=record)
        return record, grant

    def test_targeted_visual_replay_on_a_compositor_design(self):
        record, grant = self.expanded_grant()
        self.assertEqual(record["options"][0]["treatment"]["lettering"], "compositor")
        script = self.script | dict(repair=self.script["repair"][1:])
        rehearse(self.factory, grant["id"], self.answers, script)
        job = self.factory.enqueue(grant["id"])
        replay = Replay(self.answers)
        state = self.factory.work(job, Team(replay, replay))
        self.assertEqual(state["state"], "BLOCKED", state)
        self.assertEqual(state["repairs"], {"render": 1})
        attempts = agent_records.summary(self.factory, job)["attempts"]
        self.assertEqual(len(attempts), 2)
        first = attempts[0]
        last = attempts[1]
        self.assertEqual(first["trigger"], "visual")
        self.assertEqual(last["design_sha256"], digest(record))
        self.assertNotEqual(first["turns"][0]["image_sha256"], last["turns"][0]["image_sha256"])
        self.assertEqual(first["turns"][1]["image_sha256"], last["turns"][1]["image_sha256"])

    def test_combined_clearance_repairs_only_within_the_approved_design(self):
        record, grant = self.expanded_grant(geography=dict(source="copper-vale"),
                                            stream_clearance=True, road_clearance=True)
        row = record["options"][0]
        self.assertEqual(row["treatment"]["clearance"], "roads-and-streams")
        spec = row["spec"]
        # Plant stream and label overlaps only in the preferred layout.
        # The evaluator and both repairs still run on the actual printed pages.
        layout = NetworkClearance.layout

        def crowded(network, preferred, mode):
            return preferred if mode == "preferred" else layout(network, preferred, mode)

        script = self.script | dict(critic=self.script["critic"][:2] * 2)
        with patch.object(NetworkClearance, "layout", crowded):
            rehearse(self.factory, grant["id"], self.answers, script)
            job = self.factory.enqueue(grant["id"])
            replay = Replay(self.answers)
            state = self.factory.work(job, Team(replay, replay))
        self.assertEqual(state["state"], "BLOCKED", state)
        self.assertEqual(state["repairs"], {"render": 2}, state)
        result = agent_records.summary(self.factory, job)
        attempts = result["attempts"]
        self.assertEqual([a["placement"] for a in attempts], ["preferred", "alternates", "leaders"])
        self.assertEqual([a["checks"] for a in attempts], ["repair", "review", "review"])
        self.assertEqual([a["trigger"] for a in attempts], ["independent", "visual", "visual"])
        first = self.factory.jobs.runs / state["outputs"]["choice-0"]
        request = agent_records.read(first, "advice")[0]["request"]
        self.assertIn("covers a stream", request["input"]["measured_failure"])
        self.assertEqual({a["design_sha256"] for a in attempts}, {digest(record)})
        self.assertNotEqual(attempts[1]["turns"][0]["image_sha256"], attempts[2]["turns"][0]["image_sha256"])
        self.assertEqual(attempts[1]["turns"][1]["image_sha256"], attempts[2]["turns"][1]["image_sha256"])
        self.assertIsNone(attempts[-1]["decision"])
        self.assertEqual(result["best_attempt"], 1)
        self.assertTrue(attempts[1]["findings"][0]["suggest_new_draft"])

        # Even a freshly hashed response cannot repeat a move or edit protected design values.
        inputs = {k: self.factory.jobs.runs / state["outputs"][k+"-1"]
                  for k in ("render", "evaluate", "critique", "choice")}
        history = [dict(placement="alternates")]
        agent_records.check(spec, grant, inputs, history, identities={})
        seen = agent_records.read(inputs["critique"], "advice")
        for change in (dict(action="alternates"), dict(road_clearance=False), dict(feature="stop-2"),
                       dict(stop_type_pt=14), dict(trail_pt=3), dict(inks="alternative"), dict(frame_pt=[360, 420])):
            action = agent_records.read(inputs["choice"], "advice")
            action[0]["answer"].update(change)
            action[0]["answer_sha256"] = digest(action[0]["answer"])
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "approved move"):
                agent_records.manifest(spec, grant, inputs, history, seen, action)

    def test_permissions_are_versioned_and_script_is_never_a_live_model(self):
        self.assertEqual(self.spec["version"], "0.2")
        old = grant(self.factory, self.approval)
        for worker, record, schema in ((VISUAL_VERSION, old, "agents/approval-v2"),
                                       (AGENT_VERSION, self.grant, "agents/approval")):
            with self.assertRaises(ValueError):
                validate(schema, record)
            job = self.factory.jobs.enqueue(self.spec, record, version=worker)
            model = Replay(self.answers)
            self.assertEqual(self.factory.work(job, Team(model, model))["outputs"], {})
        for changes in (dict(max_cost_usd=3), dict(design_sha256=None), dict(agents=old["agents"])):
            self.assertFalse(self.factory.authority.verify_agents(self.spec, self.grant | changes))
        other = self.factory.approve_agents(self.approval["id"], IDENTITY, visual=True, critic="a", repair="b")
        with self.assertRaisesRegex(ValueError, "scripted-critic"):
            rehearse(self.factory, other["id"], self.answers, self.script)
        self.assertFalse(self.answers.exists())

        class Free:
            cost_usd = 0

            def answer(self, *args):
                raise AssertionError("Should never be called")

        stages = Team(Free(), Replay(self.answers)).stages({"grant": self.grant}, self.base)
        with self.assertRaisesRegex(ValueError, "saved answers"):
            stages["critique"](self.spec, {}, self.base, history=[])

    def test_replay_survives_interruption_in_each_role_and_binds_the_review(self):
        result = rehearse(self.factory, self.grant["id"], self.answers, self.script)
        self.assertEqual(result["answers"], 6)
        job = self.factory.enqueue(self.grant["id"])
        self.assertEqual(self.factory.jobs.version(job), VISUAL_VERSION)
        model = Replay(self.answers)
        team = Team(model, model)
        saved = Saved._save
        calls = []

        def interrupt(adapter, path, record):
            saved(adapter, path, record)
            calls.append(path.name)
            if len(calls) in (2, 4):  # First visual observation and the resulting targeted repair.
                raise SystemExit

        with patch.object(Saved, "_save", interrupt), patch.object(model, "answer", wraps=model.answer) as replay:
            for _ in range(2):
                with self.assertRaises(SystemExit):
                    self.factory.work(job, team)
                expire(self.factory.jobs.runs)
            status = self.factory.work(job, team)
            self.assertEqual(replay.call_count, len(set(calls)))
        self.assertEqual(len(calls), 6)
        self.assertEqual(status["state"], "BLOCKED")
        self.assertEqual(status["repairs"], dict(render=2, critique=1, choice=1))
        summary = agent_records.summary(self.factory, job)
        self.assertEqual(summary["best_attempt"], 2)
        first, second, last = summary["attempts"]
        self.assertEqual([r["trigger"] for r in (first, second, last)], ["independent", "visual", None])
        self.assertEqual([t["role"] for t in first["turns"]], ["repair"])
        self.assertEqual(last["design_sha256"], digest(self.design))
        self.assertEqual(last["outcome"], "needs_human_review")
        self.assertEqual(last["turns"][0]["model"]["revision"], digest(self.script))
        self.assertEqual(last["turns"][0]["model"]["provider"], "synthetic-rehearsal")
        self.assertNotEqual(second["turns"][0]["image_sha256"], last["turns"][0]["image_sha256"])
        self.assertEqual(second["turns"][1]["image_sha256"], last["turns"][1]["image_sha256"])
        packet = self.base / "packet"
        self.assertFalse(human_review.prepare(self.factory, job, packet)["can_approve"])
        self.assertEqual(json.loads((packet / "template.json").read_bytes())["binding"], summary["binding"])
        self.assertEqual((packet / "artifacts/atlas.pdf").read_bytes(),
                         (self.factory.jobs.runs / last["map"]).read_bytes())
        self.assertFalse((packet / "agent-run.json").exists())
        self.assertEqual(self.factory.work(job, team), status)
        # A self-consistent answer digest alone cannot authorize fabricated questions or off-sheet moves.
        inputs = {k: self.factory.jobs.runs / status["outputs"][k+"-1"]
                  for k in ("render", "evaluate", "critique", "choice")}
        pins = {"repair": first["turns"][0]["model"] | dict(revision="other")}
        with self.assertRaisesRegex(ValueError, "model changed"):
            agent_records.check(self.spec, self.grant, inputs, [dict(placement="alternates")], identities=pins)
        for wrong in ("feature", "question", "action", "model"):
            seen, action = [agent_records.read(inputs[stage], "advice") for stage in ("critique", "choice")]
            if wrong == "feature":
                seen[0]["answer"]["feature"] = "stop-7"
                seen[0]["answer_sha256"] = digest(seen[0]["answer"])
            elif wrong == "question":
                action[0]["request"]["input"]["finding"]["feature"] = "stop-3"
                action[0]["request_sha256"] = digest(action[0]["request"])
            elif wrong == "action":
                action[0]["answer"]["action"] = "alternates"
                action[0]["answer_sha256"] = digest(action[0]["answer"])
            else:
                action[0]["model"]["revision"] = None
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                agent_records.manifest(self.spec, self.grant, inputs, [dict(placement="alternates")], seen, action)
        (inputs["choice"] / "agent-run.json").write_bytes(b"{}")
        with self.assertRaises(Blocked):
            agent_records.summary(self.factory, job)

    def test_regression_restores_preceding_checked_candidate_for_human_review(self):
        self.script["critic"][2] = self.script["critic"][0] | dict(
            feature="title", severity="minor", dimension="visual_hierarchy")
        rehearse(self.factory, self.grant["id"], self.answers, self.script)
        job = self.factory.enqueue(self.grant["id"])
        model = Replay(self.answers)
        self.factory.work(job, Team(model, model))
        summary = agent_records.summary(self.factory, job)
        self.assertEqual(summary["best_attempt"], 1)
        # This legacy workshop job keeps its original advice even on the selected proof.
        selected = summary["attempts"][1]["findings"][0]
        self.assertEqual(selected["verdict"], "concern")
        self.assertFalse(selected["suggest_new_draft"])
        self.assertTrue(summary["attempts"][2]["findings"][0]["suggest_new_draft"])
        packet = self.base / "packet"
        human_review.prepare(self.factory, job, packet)
        self.assertEqual((packet / "artifacts/atlas.pdf").read_bytes(),
                         (self.factory.jobs.runs / summary["attempts"][1]["map"]).read_bytes())

    def test_gate_and_move_scope(self):
        def report(**changes):
            rows = [dict(id=key, severity="blocking", verdict=changes.get(key, "unverified" if key in {
                "RUN-01", "VIS-01"} else "pass")) for key in self.spec["acceptance_checks"]]
            return dict(accepted=False, checks=rows)

        finding = self.script["critic"][0]

        def choose(checks, **change):
            seen = [dict(request=dict(input=dict(sheet=1)), answer=finding | change)]
            return agent_records.visual_choice(self.spec, checks, [], seen)

        for check in ("GEO-01", "SRC-01", "DEL-01"):
            blocked = report(**{check: "fail", "LBL-01": "fail"})
            self.assertEqual(list(agent_records.inspections(self.spec, blocked)), [])
            self.assertEqual(choose(blocked), (None, None))
        self.assertEqual(choose(report(), severity="minor"), (None, None))
        self.assertEqual(choose(report(), dimension="visual_hierarchy"), (None, None))
        self.assertEqual(choose(report(), feature="title"), (None, None))
        self.assertEqual(choose(report())[0], "visual")
        first = next(agent_records.inspections(self.spec, report()))
        self.assertEqual(set(first[2]), {"purpose", "audience", "sheet", "stops", "needs"})
        self.assertNotIn("stop-7", first[3]["properties"]["feature"]["enum"])

    def test_no_passing_attempt_is_diagnostic_only(self):
        script = dict(critic=[], repair=[dict(action="stop", reason="Leave the label collision unresolved.")])
        rehearse(self.factory, self.grant["id"], self.answers, script)
        job = self.factory.enqueue(self.grant["id"])
        model = Replay(self.answers)
        self.factory.work(job, Team(model, model))
        summary = agent_records.summary(self.factory, job)
        self.assertIsNone(summary["best_attempt"])
        self.assertIsNone(summary["binding"])
        attempt, = summary["attempts"]
        self.assertEqual(attempt["outcome"], "stopped")
        self.assertFalse(attempt["selected"])
        self.assertTrue((self.factory.jobs.runs / attempt["map"]).is_file())
        packet = self.base / "packet"
        for query, args in ((human_review.status, ()), (human_review.prepare, (packet,)),
                            (rubric_scores.template, ("reviewer", 1))):
            with self.subTest(query=query.__name__), self.assertRaisesRegex(Blocked, "No visual attempt"):
                query(self.factory, job, *args)
        self.assertFalse(packet.exists())

    def test_visual_correction_rejects_an_extra_advisory_row(self):
        required = set(self.spec["acceptance_checks"])
        checks = [dict(id=key, observation="measured", expected="present", evidence="sheet", tolerance="none",
                       severity="blocking", verdict="unverified" if key in {"VIS-01", "RUN-01"} else "pass")
                  for key in sorted(required)]
        extra = dict(checks[0], id="EXTRA", severity="advisory", verdict="pass")

        def correction(rows):
            report = dict(version="0.1", accepted=False, checks=rows)
            return _correction(self.spec, report, required, lambda *_: dict(placement="leaders"),
                               1, {}, (), visual=True)

        for verdict in ("pass", "fail"):
            next(c for c in checks if c["id"] == "LBL-01")["verdict"] = verdict
            with self.subTest(verdict=verdict):
                self.assertIsNotNone(correction(checks))
                self.assertIsNone(correction([*checks, extra]))
