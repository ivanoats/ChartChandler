"""A6. No model calls. Real temporary approvals are test doubles for synthetic jobs."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chart_chandler.contracts import digest
from chart_chandler.evaluate import agent_screen as screen, agent_trials
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory


MODEL = dict(provider="ollama", name="offline-test", revision="a" * 64)


class LocalScreen(unittest.TestCase):
    def setUp(self):
        self.runs = Path(self.enterContext(TemporaryDirectory()))
        self.schedule = screen.plan(MODEL)
        self.slots = self.schedule["slots"]

    def enqueue(self, index):
        factory = Factory(self.runs)
        slot = self.slots[index]
        task = agent_trials.protocol()[0]["maps"][slot["case"]]
        spec = drafts(propose(task), version="0.2")[0]
        entry = factory.store.create(spec)
        grant = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE")
        if slot["condition"] == screen.LOCAL:
            grant = factory.approve_agents(grant["id"], "TEST DOUBLE", critic=MODEL["name"], repair=MODEL["name"],
                                           visual=True)
        slot["job"] = factory.enqueue(grant["id"])
        return slot["job"]

    def test_schedule_and_ledger_are_exhaustive(self):
        self.assertEqual(len(screen.plan(MODEL, 3)["slots"]), 12)
        self.assertEqual(screen.score(self.schedule, self.runs)["coverage"]["planned"], 4)
        proposal = {k: self.schedule[k] for k in ("model", "repeats", "protocol_sha256")}
        proposal.update(version="local-screen-1", specs={"sketch": "b"*64, "walk": "c"*64}, max_cost_usd_per_job=0)
        self.assertEqual(screen.score(self.schedule, self.runs, proposal=proposal)["proposal_sha256"], digest(proposal))
        with self.assertRaisesRegex(ValueError, "local proposal"):
            screen.score(self.schedule, self.runs, proposal=proposal | dict(repeats=2))
        with self.assertRaisesRegex(ValueError, "Schedule"):
            screen.score(self.schedule | dict(slots=self.slots[:2]), self.runs)
        job = self.enqueue(1)
        with self.assertRaisesRegex(ValueError, "dedicated ledger"):
            screen.score(screen.plan(MODEL), self.runs)
        with self.assertRaisesRegex(ValueError, "Unknown activity"):
            screen.score(self.schedule, self.runs, {"unrelated": {"status": "started"}})
        self.slots[3]["job"] = job
        with self.assertRaisesRegex(ValueError, "unique"):
            screen.score(self.schedule, self.runs)

    def test_incomplete_trials_cannot_disappear_or_count_as_clean(self):
        first, failed, invalid = self.enqueue(0), self.enqueue(1), self.enqueue(2)
        (self.runs / invalid / "spec.json").write_text("{}")
        activity = {failed: dict(status="capture-failed", seconds=19, reason="private"),
                    invalid: dict(status="started", seconds=None)}
        result = screen.score(self.schedule, self.runs, activity)
        self.assertNotIn("private", str(result))
        coverage = result["coverage"]
        self.assertEqual(coverage["outcomes"], {"queued": 1, "capture-failed": 1, "invalid": 1, "not-enqueued": 1})
        self.assertEqual((coverage["attempted"], coverage["measured"], coverage["selected"]), (2, 0, 0))
        self.assertEqual((coverage["timed"], coverage["mean_timed_seconds"]), (1, 19))
        self.assertFalse(result["complete_matrix"])
        self.assertEqual(result["paired"], 0)
        self.assertTrue(all(p["delta_unresolved_faults"] is None for p in result["pairs"]))
        Factory(self.runs).work(first)
        measured = screen.score(self.schedule, self.runs, activity)["coverage"]
        self.assertEqual((measured["attempted"], measured["measured"], measured["selected"]), (3, 1, 1))
        self.assertEqual(measured["measured_counts"]["automatic_hits"], 3)

    def test_pairing_requires_matching_tasks_repeats_and_conditions_before_comparing(self):
        control, local = [slot | dict(outcome="queued") for slot in self.slots[:2]]
        for left, right in ((local, control), (control, control), (local, local),
                            (control, local | dict(case="walk")), (control, local | dict(repeat=2))):
            with self.subTest(left=left, right=right), self.assertRaises(ValueError):
                screen._pair(left, right)
        self.assertEqual(screen._pair(control, local)["status"], "missing-candidate")

    def test_abstentions_leave_missed_faults_in_paired_outcomes(self):
        job = self.enqueue(1)
        ledger = screen._ledger(self.runs, {job})
        worker = dict(ledger[job]) | dict(state="BLOCKED", started=True,
                                         last_event="independent checks incomplete or failed")
        task = agent_trials.protocol()[0]["maps"]["sketch"]
        counts = Counter(sheets_reviewed=2, sheets_abstained=2, unresolved_faults=3, missed_faults=3)
        evidence = dict(selected_attempt=1, observed_models={"critic": MODEL}, counts=counts)
        with patch.object(agent_trials, "inspect_job", return_value=evidence):
            def observe():
                return screen._observe(self.slots[1], self.runs, worker, MODEL, task, {})

            result = observe()
            self.assertEqual(result["outcome"], "abstained")
            self.assertEqual(screen._coverage([result])["measured_counts"]["missed_faults"], 3)
            control = deepcopy(result)
            control.update(condition="rules", job="0" * 32, outcome="evaluated")
            control["evidence"]["counts"]["unresolved_faults"] = 2
            self.assertEqual(screen._pair(control, result)["delta_unresolved_faults"], 1)
            control["spec_sha256"] = "b" * 64
            self.assertEqual(screen._pair(control, result)["status"], "different-inputs")
            counts["sheets_abstained"] = 1
            self.assertEqual(observe()["outcome"], "partial-abstention")
            evidence["observed_models"]["critic"] = MODEL | dict(revision="c" * 64)
            self.assertEqual(observe()["outcome"], "invalid")
