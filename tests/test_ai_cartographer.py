"""Synthetic inputs only. Model doubles have no approval or evaluator authority."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.agents import plan
from chart_chandler.agents.models import Exchange, Ollama, Waiting
from chart_chandler.agents.proof import _gate, proof
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.workflow import Factory

TASK = "Print two sheets of Copper Vale for walkers finding streams. Use large type."
PLAN = dict(source="copper-vale", audience="Walkers", purpose="Find streams", question="",
            needs=["paper", "water", "large_type"], page_budget=2, priority="detail",
            rationale="Keep stream crossings distinct on two sheets.")
CRITIQUE = dict(verdict="abstain", observation="Cannot see the name clearly",
                uncertainty="Small text", location="Upper left")


class Double:
    def __init__(self, *answers):
        self.answers = iter(answers)
        self.turns = []

    def answer(self, request, png, deadline):
        self.turns.append((request, png))
        return {"provider": "test-double"}, next(self.answers)


class AgentTests(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.output = self.base / "advisory"

    def test_proposal_is_detached_and_rebuildable(self):
        result = plan(TASK, Double(PLAN), self.output)
        spec = json.loads((self.output / "print.mapspec.json").read_bytes())
        self.assertEqual(result["drafts"][0]["spec_sha256"], digest(spec))
        self.assertEqual(spec["status"], "draft")
        self.assertEqual(resolve(spec)["design"]["label_pt"], 14)
        self.assertFalse(list(self.base.rglob("*.sqlite3")))
        with self.assertRaises(FileExistsError):
            plan(TASK, Double(PLAN), self.output)

    def test_missing_ambiguous_or_substituted_inputs_cannot_create_drafts(self):
        for i, (brief, answer) in enumerate([
            ("A trail", PLAN), ("Copper Vale for walkers", PLAN),
            ("Copper Vale on one page", PLAN), (TASK, dict(PLAN, source="juniper-wash")),
            (TASK, dict(PLAN, question="What must stay visible?")),
            (TASK, dict(PLAN, page_budget=0)), (TASK, dict(PLAN, needs=[])),
        ]):
            output = self.base / str(i)
            self.assertTrue(plan(brief, Double(answer), output)["questions"])
            self.assertFalse(list(output.glob("*.mapspec.json")))

    def test_model_cannot_inject_actions(self):
        for answer in [dict(PLAN, approved=True), dict(PLAN, source="../../etc"),
                       dict(PLAN, needs=["shell"]), dict(PLAN, page_budget=True)]:
            with self.assertRaises(ValueError):
                plan(TASK, Double(answer), self.output)
        self.assertFalse(self.output.exists())

    def test_exchange_binds_reply_to_request(self):
        model = Exchange(self.base / "exchange")
        with self.assertRaises(Waiting):
            plan(TASK, model, self.output)
        folder, = model.directory.iterdir()
        request = json.loads((folder / "request.json").read_bytes())
        reply = dict(model="synthetic", answer=PLAN, request_sha256="0"*64)
        save(folder / "reply.json", reply)
        with self.assertRaises(ValueError):
            plan(TASK, model, self.output)
        save(folder / "reply.json", dict(reply, request_sha256=digest(request)))
        self.assertEqual(plan(TASK, model, self.output)["status"], "proposed")
        log = json.loads((self.output / "advice.json").read_bytes())
        self.assertEqual(log[0]["model"]["attribution"], "unverified")

    @patch("chart_chandler.agents.models._local")
    def test_no_implicit_download_cloud_or_model_drift(self, local):
        tag = dict(name="demo:v1", size=100, digest="a"*64)
        for tags in [[], [dict(tag, remote_host="remote")]]:
            local.return_value = dict(models=tags)
            with self.assertRaises(ValueError):
                plan(TASK, Ollama(tag["name"]), self.output)
        local.side_effect = [dict(models=[tag]),
                             dict(model=tag["name"], done_reason="stop",
                                  message=dict(content=json.dumps(PLAN))),
                             dict(models=[dict(tag, digest="b"*64)])]
        with self.assertRaisesRegex(ValueError, "model changed"):
            plan(TASK, Ollama(tag["name"]), self.output)
        self.assertFalse(self.output.exists())

    @patch("chart_chandler.agents.models._local")
    def test_vision_turn_has_image_and_no_history(self, local):
        from time import monotonic
        from chart_chandler.agents.models import ask
        from chart_chandler.agents.proof import CRITIC, FINDING
        from base64 import b64decode
        from hashlib import sha256

        tag = dict(name="local:v1", size=100, digest="a"*64)
        tags = dict(models=[tag])
        local.side_effect = [tags, dict(capabilities=["completion", "vision"]), dict(model=tag["name"], done_reason="stop",
                                        message=dict(content=json.dumps(CRITIQUE))), tags]
        log = []
        ask(Ollama(tag["name"]), "critic", CRITIC, {"sheet": 1}, FINDING, log,
            monotonic() + 10, b"sheet")
        messages = local.call_args_list[2].args[2]["messages"]
        self.assertEqual([m["role"] for m in messages], ["system", "user"])
        self.assertEqual(b64decode(messages[-1]["images"][0]), b"sheet")
        self.assertEqual(log[0]["request"]["image_sha256"], sha256(b"sheet").hexdigest())
        self.assertEqual(local.call_args_list[1].args[0], "/api/show")

    @patch("chart_chandler.agents.models._local")
    def test_text_only_model_never_receives_an_image(self, local):
        from time import monotonic

        tags = dict(models=[dict(name="local:v1", size=100, digest="a"*64)])
        for details in ({}, dict(capabilities=None), dict(capabilities=["completion"])):
            local.reset_mock()
            local.side_effect = [tags, details]
            with self.subTest(details=details), self.assertRaisesRegex(ValueError, "vision model"):
                Ollama("local:v1").answer({}, b"sheet", monotonic() + 10)
            self.assertEqual([c.args[0] for c in local.call_args_list], ["/api/tags", "/api/show"])

    def test_machine_veto(self):
        paper = drafts(propose(json.loads((ROOT / "examples/intake/workshop.json").read_bytes())))[0]
        checks = [dict(id=k, severity="blocking", verdict="unverified" if k in ("RUN-01", "VIS-01")
                       else "fail" if k == "LBL-01" else "pass") for k in paper["acceptance_checks"]]
        self.assertEqual(_gate(paper, dict(accepted=False, checks=checks)), "repair")
        for invalid in [checks[1:], checks + checks[:1],
                        [dict(c, verdict="fail") if c["id"] == "SRC-01" else c for c in checks]]:
            self.assertEqual(_gate(paper, dict(accepted=False, checks=invalid)), "blocked")

    def approved(self, medium):
        factory = Factory(self.base / "test-registry")
        spec = drafts(propose(json.loads((ROOT / "examples/intake/workshop.json").read_bytes())))[medium]
        entry = factory.store.create(spec)
        approval = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · synthetic test")
        return factory, approval["id"]

    def test_no_approval_or_wrong_medium(self):
        factory, web = self.approved(1)
        for approval in ("bogus", web):
            with self.assertRaises(ValueError):
                proof(factory, approval, Double(), Double(), self.output)
        self.assertFalse(self.output.exists())

    def test_real_renders_fresh_blind_critics_and_independent_checks(self):
        factory, approval = self.approved(0)
        producer = Double(dict(action="alternates", reason="Give crowded names more space."))
        critic = Double(*[CRITIQUE]*4)
        result = proof(factory, approval, producer, critic, self.output)
        self.assertEqual(result["status"], "needs_human_review")
        self.assertEqual([r["placement"] for r in result["attempts"]], ["preferred", "alternates"])
        self.assertEqual(len(critic.turns), 4)
        self.assertEqual(len(producer.turns), 1)
        for i, (request, png) in enumerate(critic.turns):
            self.assertEqual(request["role"], "critic")
            self.assertEqual(set(request["input"]), {"sheet", "purpose", "audience"})
            path = self.output / f"attempt-{i//2}"
            self.assertEqual(png, (path / "render" / f"page-0{i%2+1}.png").read_bytes())
            qa = json.loads((path / "qa.json").read_bytes())
            self.assertFalse(qa["accepted"])
            checks = {c["id"]: c["verdict"] for c in qa["checks"]}
            self.assertEqual(checks["LBL-01"], "fail" if i < 2 else "pass")
            self.assertEqual(checks["VIS-01"], "unverified")
        self.assertIn("measured_failure", producer.turns[0][0]["input"])

    def test_cannot_change_scale_or_repeat_a_placement(self):
        factory, approval = self.approved(0)
        for action in ("rescale", "preferred", "accept"):
            with self.assertRaisesRegex(ValueError, "Invalid repair"):
                proof(factory, approval, Double(dict(action=action, reason="No")),
                      Double(CRITIQUE, CRITIQUE), self.base / action)
            self.assertFalse((self.base / action / "attempt-1").exists())
