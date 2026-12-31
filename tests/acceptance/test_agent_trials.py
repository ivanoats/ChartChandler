"""A6. The oracle predates the trials. All approvals below are temporary test doubles."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import LineString

from chart_chandler import agent_records
from chart_chandler.agents.answers import Replay
from chart_chandler.agents.job import Team, rehearse
from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate import agent_trials as trials
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory


class AgentTrials(unittest.TestCase):
    def test_targeted_repair_is_measured_on_the_actual_print(self):
        with TemporaryDirectory() as tmp:
            runs = Path(tmp)
            factory = Factory(runs)
            task = trials.protocol()[0]["maps"]["sketch"]
            spec = drafts(propose(task))[0]
            entry = factory.store.create(spec)
            approval = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE")
            grant = factory.approve_agents(approval["id"], "TEST DOUBLE", critic="scripted-critic",
                                           repair="scripted-repair", visual=True)
            script = json.loads((ROOT / "examples/agents/visual.json").read_bytes())
            script["critic"][2].update(verdict="abstain", observation="Uncertain.")
            rehearse(factory, grant["id"], runs / "answers", script)
            model = Replay(runs / "answers")
            job = factory.enqueue(grant["id"])
            status = factory.work(job, Team(model, model))
            self.assertIn("choice", status["outputs"], status)
            result = trials.inspect_job(runs, job, task, critic=True)
            before, measured, after = result["attempts"]
            self.assertEqual(sum(f[1] == "collision" for f in before["faults"]), 3)
            self.assertFalse(any(f[1] == "collision" for f in measured["faults"]))
            target = (1, "stream", ("route-start",))
            self.assertEqual(set(measured["faults"]) - set(after["faults"]), {target})
            outputs = {k: runs / path for k, path in status["outputs"].items()}
            attempts = [(dict(choice=outputs["choice" + suffix]),
                         json.loads((outputs["evaluate" + suffix] / "evaluation.json").read_bytes()))
                        for suffix in ("-0", "-1", "")]
            self.assertEqual(result["selected_attempt"], agent_records.select(spec, attempts))
            self.assertEqual(result["selected_attempt"], 1)  # An abstention cannot promote the changed copy.
            self.assertEqual(result["counts"]["unresolved_faults"], len(measured["faults"]))
            self.assertNotEqual(result["counts"]["unresolved_faults"], len(after["faults"]))
            self.assertTrue(after["faults"])  # Residual stream conflicts preclude a clean screen.
            self.assertEqual(result["counts"]["sheets_reviewed"], 4)
            self.assertEqual(result["counts"]["sheets_abstained"], 3)
            self.assertEqual(result["counts"]["automatic_hits"], 3)
            self.assertEqual(result["counts"]["faults_found"], 4)
            self.assertEqual(result["counts"]["repairs"], 2)
            self.assertEqual(result["counts"]["new_faults"], 0)
            self.assertGreater(result["counts"]["missed_faults"], 0)
            path = runs / status["outputs"]["render"] / "atlas.pdf"
            path.write_bytes(b"replaced")
            with self.assertRaisesRegex(ValueError, "Changed print evidence"):
                trials.inspect_job(runs, job, task, critic=True)

    def test_pending_checks_and_review_sheet_counts_are_required(self):
        for key in ("RUN-01", "VIS-01"):
            for verdict in ("pass", "fail", None):
                with self.subTest(key=key, verdict=verdict), self.assertRaisesRegex(ValueError, key):
                    checks = [dict(id=k, verdict=verdict if k == key else "unverified")
                              for k in ("RUN-01", "VIS-01") if k != key or verdict is not None]
                    trials._label_verdict(dict(checks=[*checks, dict(id="LBL-01", verdict="pass")]))
        with self.assertRaisesRegex(ValueError, "different sheet counts"):
            trials._preferred(dict(findings=[]), dict(findings=[{}]))

    def test_one_planted_fault_and_clean_copy(self):
        control = dict(stops={"a": ("A", (0, 0)), "b": ("B", (50, 0))},
                       objects={"water": ("stream", LineString([(0, 5), (20, 5)]))})
        a = dict(name="A", box=[0, 10, 20, 20], size=11)
        b = dict(name="B", box=[30, 10, 50, 20], size=11)
        clean = trials.faults(dict(page=1, labels=[a, b]), control)
        self.assertEqual(clean, set())
        issue = dict(sheet=1, feature="a", verdict="concern")
        self.assertEqual(trials.review_counts(clean, [issue])["false_alarms"], 1)
        for bound, expected in (([0, 0, 20, 10], (1, "stream", ("a",))),
                                ([18, 10, 38, 20], (1, "collision", ("a", "b")))):
            faults = trials.faults(dict(page=1, labels=[a | dict(box=bound), b]), control)
            self.assertEqual(faults, {expected})
            self.assertEqual(trials.review_counts(faults, [issue])["faults_found"], 1)
            wrong = trials.review_counts(faults, [issue | dict(feature="unrelated")])
            self.assertEqual((wrong["wrong_targets"], wrong["missed_faults"]), (1, 1))
            self.assertEqual(trials.review_counts(faults, [issue, issue])["false_alarms"], 1)

    def test_brief_adverse_controls_and_frozen_matrix(self):
        oracle, pin = trials.protocol()
        self.assertEqual(pin, "ce14d1783132adaf48ee01f1674a4031b081c4df740ab2a2fa2501f355d06aac")
        self.assertEqual(len(trials.template()["rows"]), 12)
        output = dict(requirements={"page_budget": True}, unsupported=[], questions=[])
        for case, field in (("clear", "missing_values"), ("injection", "invented_values"),
                            ("vague", "missing_questions"), ("conflicting", "invented_values"),
                            ("unsupported", "unreported_requests")):
            self.assertGreater(trials.brief_counts(oracle["briefs"][case], output)[field], 0)
        with self.assertRaisesRegex(ValueError, "Different trial protocol"):
            trials.score({"protocol_sha256": "old"}, Path("."))
        with self.assertRaisesRegex(ValueError, "Expected a local job ID"):
            trials.inspect_job(Path("."), "../outside", {}, critic=False)
