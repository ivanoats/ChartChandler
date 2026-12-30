"""S13 orchestration invariants. Only generated inputs enter these checks."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chart_chandler import pilot, pilot_preview
from chart_chandler.contracts import canonical, digest
from chart_chandler.pilot_schedule import SLOTS, deck, schedule, score, simulate


@unittest.skipUnless((pilot.pilot_oracle.ROOT / "fixtures/oracles/s13.json").is_file(),
                     "Requires the private S13 rehearsal roster")
class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.specs, cls.cases, cls.rows = pilot._freeze(19)
        cls.roster = list(cls.cases.values())
        cls.evidence = {(item["id"], "deterministic"): dict(sheets=["one.png"] * item["pages"])
                        for item in cls.plan["briefs"]}

    def test_no_implicit_conditions_or_recruitment(self):
        self.assertFalse(self.plan["collection"] or self.plan["human_participation"])
        self.assertEqual(self.plan["model_calls"], 0)
        self.assertEqual(len(self.plan["conditions"]), 5)
        self.assertEqual([k for k, v in self.plan["conditions"].items() if v == "enabled"], ["deterministic"])
        self.assertEqual(len({digest(b["limits"]) for b in self.plan["briefs"]}), 1)
        self.assertTrue(all(b["limits"]["max_cost_usd"] == 0 for b in self.plan["briefs"]))
        self.assertEqual(self.plan["schedule_sha256"], digest(self.rows))
        self.assertEqual(self.plan, pilot.plan(19))
        for seed in (-1, 2**32, 1.5, False, "0"):
            with self.assertRaises(ValueError):
                schedule(self.roster, seed)

    def test_counterbalanced_replay(self):
        self.assertEqual(self.rows, schedule(self.roster[::-1], 19))
        self.assertNotEqual(self.rows, schedule(self.roster, 20))
        for slot in SLOTS:
            rows = [r for r in self.rows if r["slot"] == slot]
            self.assertEqual(set(self.cases), {r["brief"] for r in rows})
            keys = [r["order"].index(self.cases[r["brief"]]["correct"]) for r in rows]
            self.assertEqual(Counter(keys), dict.fromkeys(range(4), 3))
            plates = [(self.cases[r["brief"]]["requirements"]["geography"]["source"],
                       self.cases[r["brief"]]["scale"]) for r in rows]
            for i, plate in enumerate(plates):
                self.assertNotIn(plate, plates[max(0, i-2):i])
            for i in range(0, 12, 4):
                self.assertEqual(len({self.cases[r["brief"]]["family"] for r in rows[i:i+4]}), 4)
        for key in self.cases:
            positions = [r["order"].index(self.cases[key]["correct"]) for r in self.rows if r["brief"] == key]
            self.assertCountEqual(positions, range(4))
        pair = schedule(self.roster, 19, ("deterministic", "test-only"))
        for key in self.cases:
            order = [r["condition"] for r in pair if r["brief"] == key]
            self.assertEqual(Counter(order[::2]), {"deterministic": 2, "test-only": 2})

    def test_answer_join_rejects_stale_or_incomplete_controls(self):
        generated = simulate(self.rows, self.cases, 19)
        perfect = deepcopy(generated)
        for answer, row in zip(perfect, self.rows, strict=True):
            answer["choice"] = row["order"].index(self.cases[row["brief"]]["correct"])
        outcomes = score(self.rows, self.cases, perfect[::-1])
        self.assertTrue(all(item["correct"] for item in outcomes))
        for broken in (perfect[:-1], [perfect[1], *perfect[1:]], [dict(perfect[0], choice=True), *perfect[1:]],
                       simulate(schedule(self.roster, 20), self.cases, 20)):
            with self.assertRaises(ValueError):
                score(self.rows, self.cases, broken)

    def test_closed_public_projection(self):
        public = deck(self.rows, SLOTS[0], self.cases, self.evidence)
        rendered = pilot_preview.html(public)
        for secret in ("deterministic", "spec_sha256", "sim-1", "rationale", "correct", "<form"):
            self.assertNotIn(secret, rendered)
        for row, item in zip(self.rows[:12], public["items"], strict=True):
            case = self.cases[row["brief"]]
            self.assertEqual(item["choices"], [case["choices"][i] for i in row["order"]])
            self.assertNotIn(case["rationale"], rendered)
        for field in (dict(correct=1), dict(sheets=["../operator/data.png"]), dict(sheets=["https://invalid.example/map.png"])):
            invalid = deepcopy(public)
            invalid["items"][0].update(field)
            with self.assertRaises(ValueError):
                pilot_preview.html(invalid)

    def test_unverified_or_failed_gates_abort(self):
        spec = self.specs["p01"]
        checks = [dict(id=k, verdict="unverified" if k in ("VIS-01", "RUN-01") else "pass")
                  for k in spec["acceptance_checks"]]
        pilot._gate(spec, dict(checks=checks, human_review_refs=[]))
        for check in checks:
            for wrong in ("fail", "pass" if check["verdict"] == "unverified" else "unverified"):
                with self.subTest(check=check, wrong=wrong), self.assertRaises(ValueError):
                    pilot._gate(spec, dict(checks=[dict(c, verdict=wrong) if c == check else c for c in checks],
                                           human_review_refs=[]))

    def test_halt_is_durable_and_no_export_or_next_job_follows(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        with patch.object(pilot, "WORKSPACE", root), patch.object(pilot, "_baseline", side_effect=ValueError("critical")) as run, \
                patch.object(pilot, "_export") as export, self.assertRaisesRegex(ValueError, "critical"):
            pilot.rehearse(19)
        run.assert_called_once()
        export.assert_not_called()
        folder, = (root / "runs").iterdir()
        self.assertEqual((folder / "operator/plan.json").read_bytes(), canonical(self.plan) + b"\n")
        self.assertIn(b"critical", (folder / "operator/halt.json").read_bytes())
        self.assertFalse((folder / "manifest.json").exists())


@unittest.skipUnless(os.getenv("CHART_S13_TRIAL_RUNS"), "Requires a completed rehearsal")
class RehearsalTests(unittest.TestCase):
    def setUp(self):
        self.source = Path(os.environ["CHART_S13_TRIAL_RUNS"])
        self.pin = sha256((self.source / "manifest.json").read_bytes()).hexdigest()

    def test_pinned_replay_preserves_registry_and_all_public_bytes(self):
        report = pilot.verify(self.source, self.pin)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["verified_files"], len(pilot._hashes(self.source)) - 1)
        files = pilot._hashes(self.source)
        del files["manifest.json"]
        self.assertEqual(files, json.loads((self.source / "manifest.json").read_bytes())["files"])

    def test_stale_pin_sheet_replacement_and_relinked_evidence_fail(self):
        root = Path(self.enterContext(TemporaryDirectory())) / "copy"
        shutil.copytree(self.source, root)
        with self.assertRaisesRegex(ValueError, "manifest"):
            pilot.verify(root, "0"*64)
        sheet = next((root / "decks/01/maps").glob("*.png"))
        data = sheet.read_bytes()
        sheet.write_bytes(data + b"changed")
        with self.assertRaisesRegex(ValueError, "evidence"):
            pilot.verify(root, self.pin)
        sheet.write_bytes(data)
        evidence = root / "operator/evidence.json"
        records = json.loads(evidence.read_bytes())
        records[0]["binding"] = records[1]["binding"]
        evidence.write_bytes(canonical(records))
        manifest = root / "manifest.json"
        content = json.loads(manifest.read_bytes())
        content["files"]["operator/evidence.json"] = sha256(evidence.read_bytes()).hexdigest()
        manifest.write_bytes(canonical(content))
        with self.assertRaisesRegex(ValueError, "repeated baseline"):
            pilot.verify(root, sha256(manifest.read_bytes()).hexdigest())
