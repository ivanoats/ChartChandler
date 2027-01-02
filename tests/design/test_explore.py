"""Exercise the local design contract without a provider or user approval."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import cli
from chart_chandler.agents import budget, design
from chart_chandler.contracts import ROOT, canonical, digest, save
from chart_chandler.intake import propose
from chart_chandler.workflow import Factory


class Explore(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.root)))
        self.plan = propose(json.loads((ROOT / "examples/agents/crossings.json").read_bytes()))
        save(self.root / "plan.json", self.plan)

    def command(self, directory, *extra, code=0):
        args = ["cc", "agent-design", str(self.root / "plan.json"), "--explore", "--output", str(directory), *extra]
        with (patch.object(sys, "argv", args), redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err):
            self.assertEqual(cli.main(), code, err.getvalue())
            if not code:
                return json.loads(out.getvalue())

    def test_review_files_can_be_rebuilt_without_a_job(self):
        root = self.root / "first"
        summary = self.command(root)
        record = json.loads((root / "designs.json").read_bytes())
        self.assertEqual(record["turn"]["model"]["provider"], "rules")
        self.assertEqual(summary["version"], "design-2")
        self.assertTrue(record["advisory_only"])
        self.assertFalse((self.root / "runs").exists())
        self.assertEqual(len(summary["options"]), 3)
        self.assertEqual(len(record["comparisons"]), 3)
        for n, row in enumerate(record["options"], 1):
            self.assertEqual((root / f"option-{n}.mapspec.json").read_bytes(), canonical(row["spec"]) + b"\n")
        again = self.root / "replay"
        with patch.object(design.Explorer, "answer", side_effect=AssertionError("Unexpected new answer")):
            self.assertEqual(self.command(root), summary)
            self.assertEqual(self.command(again, "--answers", str(root / "answers")), summary)
        pdf = root / "comparison.pdf"
        self.assertEqual(pdf.read_bytes(), (again / pdf.name).read_bytes())
        pdf.write_bytes(b"preserve")
        self.command(root, code=2)
        self.assertEqual(pdf.read_bytes(), b"preserve")

    def test_reordering_even_valid_combinations_cannot_change_a_saved_design(self):
        path = self.root / "answers"
        record = design.offer(self.plan, path, explore=True)
        turn = record["turn"]
        saved = path / (turn["request_sha256"] + ".json")
        data = json.loads(saved.read_bytes())
        data["answer"]["choices"].reverse()
        data["answer_sha256"] = digest(data["answer"])
        saved.write_bytes(canonical(data))
        with self.assertRaisesRegex(ValueError, "policy"):
            design.offer(self.plan, path, explore=True)

    def test_approval_binds_only_the_selected_draft_and_exact_offer(self):
        registry = Factory(self.root / "jobs")
        offer = design.offer(self.plan, self.root / "answers", explore=True)
        option = offer["options"][1]
        spec = option["spec"]
        draft = registry.store.create(spec)
        identity = "TEST DOUBLE"
        approval = registry.authority.approve(draft["id"], digest(spec), identity)
        proposal = budget.propose(registry, approval["id"], "scripted-critic", "scripted-repair", 0, design=offer)
        changed = deepcopy(offer)
        changed["options"][0]["reasons"]["palette"] = "replaced"
        with self.assertRaises(ValueError):
            budget.confirm(registry, proposal, proposal["sha256"], identity, design=changed)
        grant = budget.confirm(registry, proposal, proposal["sha256"], identity, design=offer)["grant"]
        self.assertTrue(registry.authority.verify_agents(spec, grant))
        self.assertFalse(registry.authority.verify_agents(offer["options"][0]["spec"], grant))
        self.assertEqual(grant["design_sha256"], digest(offer))
