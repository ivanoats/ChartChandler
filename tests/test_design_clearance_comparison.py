"""Check the diagnostic control against a fresh factory proof from the same offer."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.workflow import Factory
from scripts import compare_design_clearance as comparison


class MatchedPrints(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        brief = json.loads((ROOT / "examples/agents/crossings.json").read_bytes())
        request = propose(dict(brief, stream_clearance=True, road_clearance=True))
        self.row = design.offer(request, self.root / "answers", explore=True)["options"][0]

    def test_control_keeps_engine_and_scope_without_altering_the_job(self):
        folder = self.root / "control"
        spec = self.row["spec"]
        result = comparison.control(folder, spec)
        control = json.loads((folder / "control.mapspec.json").read_bytes())
        answers = control["reviewed_proposal"]["answers"]
        self.assertEqual(answers["lettering"], "classic")
        self.assertNotIn("stream_clearance", answers)
        self.assertNotIn("road_clearance", answers)
        self.assertEqual(dict(answers, stream_clearance=True, road_clearance=True),
                         spec["reviewed_proposal"]["answers"])
        self.assertEqual(digest(spec), self.row["spec_sha256"])
        self.assertTrue((folder / "render/atlas.pdf").is_file())
        self.assertNotIn("trial", result)
        proof = comparison.proof(Factory(self.root / "jobs"), self.row)
        self.assertEqual(proof["trial"]["spec_sha256"], self.row["spec_sha256"])
        self.assertEqual(len(proof["trial"]["attempts"]), 1)
        self.assertEqual(result["edition"], proof["treatment"]["edition"])
        self.assertEqual([s["labels"] for s in result["sheets"]], [s["labels"] for s in proof["sheets"]])
        self.assertGreater(sum(s["stream_hits"] for s in result["sheets"]), 0)
        self.assertEqual(sum(s["stream_hits"] for s in proof["sheets"]), 0)
        self.assertIn("clear of every stream", proof["geography"])

    def test_mismatched_controls_stop_before_drawing(self):
        folder = self.root / "mismatch"
        for field, value in (("scale", 12345), ("frame_pt", [100, 200]), ("label_pt", 9)):
            with self.subTest(field=field):
                spec = deepcopy(self.row["spec"])
                spec["reviewed_proposal"][field] = value
                with self.assertRaisesRegex(ValueError, f"Different {field}"):
                    comparison.control(folder, spec)
        spec = deepcopy(self.row["spec"])
        spec["layers"].pop()
        with self.assertRaisesRegex(ValueError, "Control changed layers"):
            comparison.control(folder, spec)
        self.assertFalse(folder.exists())
