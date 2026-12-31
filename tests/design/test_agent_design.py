"""Synthetic controller tests. No user or model takes part in these approvals."""
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import cli
from chart_chandler.agents import budget, design
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.intake import propose
from chart_chandler.workflow import Factory

USER = "TEST DOUBLE · synthetic test"
MODELS = dict(critic="scripted-critic", repair="scripted-repair")


class DesignTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.factory = Factory(self.root / "runs")
        self.inputs = dict(audience="Walk leaders", purpose="Trace the trail near streams.",
                           geography=dict(source="juniper-wash"), page_budget=3, needs=["water", "paper"])
        self.proposal = propose(self.inputs)
        self.offer = design.offer(self.proposal, self.root / "saved")
        self.spec = self.offer["options"][0]["spec"]
        self.approval = self.approve(self.spec)

    def approve(self, spec):
        entry = self.factory.store.create(spec)
        return self.factory.authority.approve(entry["id"], digest(spec), USER)["id"]

    def command(self, *args, code=0):
        with (patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.root)),
              patch.object(sys, "argv", ["chart-chandler", *map(str, args)]),
              patch.object(sys, "stdout", io.StringIO()) as out, patch.object(sys, "stderr", io.StringIO()) as err):
            self.assertEqual(cli.main(), code, err.getvalue())
            if out.getvalue():
                return json.loads(out.getvalue())

    def test_resume_replay_and_evidence(self):
        with patch.object(design.Registry, "answer", side_effect=AssertionError("asked twice")):
            self.assertEqual(design.offer(self.proposal, self.root / "saved"), self.offer)
        replay = design.offer(self.proposal, self.root / "new", replay=self.root / "saved")
        self.assertEqual(replay, self.offer)
        self.assertEqual(len(replay["options"]), 3)
        for option in replay["options"]:
            spec = option["spec"]
            for key in ("layers", "geography", "sources", "purpose", "audience"):
                self.assertEqual(spec[key], self.spec[key])
            self.assertFalse(option["omissions"])
            self.assertEqual(design.binding(replay, digest(spec)), digest(self.offer))
        with self.assertRaises(ValueError):
            design.binding(replay, "a"*64)
        replay["options"][0]["spec"]["title"] = "Changed"
        with self.assertRaises(ValueError):
            design.binding(replay, digest(self.spec))
        with self.assertRaises(ValueError):
            design.offer(self.proposal | dict(answers_sha256="a"*64), self.root / "bad")

    def test_consent_is_specific_and_positive_caps_cannot_enqueue(self):
        p = budget.propose(self.factory, self.approval, **MODELS, design=self.offer)
        self.assertEqual(p["suggested_usd"], [3, 5, 8, 13, 21, 34, 55, 89, 144])
        self.assertEqual(p["proposal"]["max_cost_usd"], 3)
        self.assertEqual(p["proposal"]["unit"], "per map job")
        for invalid in (None, {}, [], {"proposal": None}, {"proposal": {"approval_id": self.approval}},
                        {"proposal": {"models": MODELS}}, {"proposal": {"models": [], "approval_id": self.approval}}):
            with self.assertRaises(ValueError):
                budget.confirm(self.factory, invalid, p["sha256"], USER)
        for cap in (-1, True, 0.5):
            with self.assertRaises(ValueError):
                budget.propose(self.factory, self.approval, **MODELS, max_cost_usd=cap)
        for edits in (dict(max_cost_usd=0), dict(models=MODELS | dict(repair="other")),
                      dict(approval_id=self.approve(self.spec)), dict(design_sha256=None)):
            changed = p | dict(proposal=p["proposal"] | edits)
            with self.assertRaises(ValueError):
                budget.confirm(self.factory, changed, p["sha256"], USER, design=self.offer)
        with self.assertRaises(ValueError):
            budget.confirm(self.factory, p, p["sha256"], USER)
        result = budget.confirm(self.factory, p, p["sha256"], USER, design=self.offer)
        self.assertFalse(result["executable"])
        self.assertNotIn("grant", result)
        with self.assertRaises(ValueError):
            self.factory.enqueue(result["sha256"])

    def test_grant_requires_the_stored_offer_and_confirmed_terms(self):
        proposal = budget.propose(self.factory, self.approval, **MODELS, max_cost_usd=0, design=self.offer)
        grant = budget.confirm(self.factory, proposal, proposal["sha256"], USER, design=self.offer)["grant"]
        self.assertEqual(grant["budget_sha256"], proposal["sha256"])
        verify = self.factory.authority.verify_agents
        self.assertTrue(verify(self.spec, grant))
        for key in ("design_sha256", "budget_sha256"):
            self.assertFalse(verify(self.spec, grant | {key: "b"*64}))
        with self.factory.store.connect() as db:
            db.execute("UPDATE visual_designs SET offer=? WHERE grant_id=?", (b"{}", grant["id"]))
        self.assertFalse(verify(self.spec, grant))
        with self.assertRaises(ValueError):
            self.factory.enqueue(grant["id"])

    def test_cli_paragraph_to_design_and_real_marks(self):
        jobs = []
        for i, task in enumerate(("trace the trail near streams", "locate woodland along the trail")):
            d = self.root / str(i)
            text = self.root / "request.txt"
            text.write_text(f"Help families {task} in Juniper Wash. Use three printed pages.")
            brief = self.command("agent-brief", text, "--output", d)
            self.assertEqual(brief["status"], "draft")
            plan = self.command("propose", d / "requirements.json")
            self.assertEqual(plan, propose(brief["requirements"]))
            save(d / "plan.json", plan)
            self.command("agent-design", d / "plan.json", "--output", d / "options")
            record = json.loads((d / "options/designs.json").read_bytes())
            for option in record["options"][:1 if i else 2]:
                job = self.factory.enqueue(self.approve(option["spec"]))
                state = self.factory.work(job)
                self.assertEqual(state["state"], "BLOCKED", state["state"])
                jobs.append(job)
            if not i:
                path = d / "options/designs.json"
                report = self.command("agent-compare", path, *jobs)
                self.assertEqual(len(report["groups"][0]["pairs"]), 1)
                first = record["options"][0]["treatment"]
        self.assertNotEqual(first["palette"], record["options"][0]["treatment"]["palette"])
        with self.assertRaises(ValueError):
            design.compare(self.factory, record, jobs)
        self.command("prepare-review", jobs[-1], "--output", self.root / "packet")

    def test_cli_saved_visual_job(self):
        plan = self.command("propose", ROOT / "examples/intake/workshop.json")
        save(self.root / "plan.json", plan)
        directory = self.root / "options"
        self.command("agent-design", self.root / "plan.json", "--output", directory)
        row = self.command("draft", directory / "option-1.mapspec.json")
        approved = self.command("approve", row["id"], "--sha256", row["spec_sha256"], "--reviewer", USER)
        record = directory / "designs.json"
        p = self.command("agent-budget", approved["id"], "--critic-model", MODELS["critic"],
                         "--repair-model", MODELS["repair"], "--max-cost-usd", 0, "--design", record)
        self.assertEqual(self.command("agent-budget", approved["id"], "--design", record), p)
        self.command("agent-budget", approved["id"], "--max-cost-usd", 5, code=2)
        self.command("agent-budget", approved["id"], "--critic-model", "only-one", code=2)
        save(directory / "budget.json", p)
        grant = self.command("agent-confirm", directory / "budget.json", "--sha256", p["sha256"],
                             "--reviewer", USER, "--confirm-user-approval", "--design", record)["grant"]
        self.assertEqual(grant["design_sha256"], digest(json.loads(record.read_bytes())))
        answers = self.root / "answers"
        self.command("agent-rehearse", grant["id"], ROOT / "examples/agents/visual.json", "--output", answers)
        job = self.factory.enqueue(grant["id"])
        self.command("work", job, "--answers", answers, code=1)
        self.command("prepare-review", job, "--output", self.root / "packet")
        report = self.command("agent-summary", job)
        self.assertEqual(len(report["attempts"]), 3)
        self.assertEqual(report["cost_usd"], 0)
