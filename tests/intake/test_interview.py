import json
from pathlib import Path
import unittest

from chart_chandler.intake import interview, revise


class InterviewTests(unittest.TestCase):
    def setUp(self):
        self.brief = json.loads(Path(__file__).with_name("brief.json").read_text())

    def test_task_drives_choice(self):
        for task, medium, detail in [
            ("publish", "print", {}),
            ("illustrate", "graphic", {}),
            ("explore", "web", {"interaction": "Compare endpoints by zooming."}),
            ("edit", "gis", {"attributes": "Edit waypoint names."}),
            ("analyse", "gis", {"attributes": "Calculate lengths in metres."}),
        ]:
            with self.subTest(task=task):
                plan = interview(revise(self.brief, {"task": task, **detail}))
                self.assertEqual(plan["medium"], medium)
                self.assertEqual(plan["status"], "draft")
                self.assertFalse(plan["questions"])
                self.assertTrue(plan["rationale"])
                self.assertGreaterEqual(len(plan["alternatives"]), 3)
                self.assertEqual(len(set(plan["profiles"])), 3)

    def test_ambiguous_request_stays_open(self):
        for brief in ({}, {"task": ["publish", "explore"]}, {"task": "workflow"},
                      {"task": "workflow", "workflow_constraints": {"print": "Need editing"}}):
            result = interview(brief)
            self.assertIsNone(result["medium"])
            self.assertTrue(result["questions"])
            self.assertEqual(result["status"], "draft")

    def test_workflow_requires_proof_against_each_option(self):
        needs = {"print": "Record updates", "graphic": "Track revisions",
                 "gis": "Collect user decisions", "web": "Manage sequential review"}
        result = interview(revise(self.brief, {"task": "workflow", "workflow_constraints": needs}))
        self.assertEqual(result["medium"], "application")
        self.assertEqual(result["status"], "draft")

    def test_adaptive_questions(self):
        for patch, word in [
            ({"task": "explore"}, "keyboard"), ({"task": "edit"}, "attributes"),
            ({"page": None}, "binding"), ({"rights": "unknown"}, "permissions"),
            ({"max_cost_usd": 1}, "zero"), ({"max_cost_usd": False}, "zero"),
            ({"omissions": [" Route "]}, "both"), ({"essential_layers": []}, "essential"),
        ]:
            with self.subTest(patch=patch):
                questions = interview(revise(self.brief, patch))["questions"]
                self.assertEqual(len(questions), 1)
                self.assertIn(word, questions[0])

    def test_new_revision_is_separate_and_cannot_grant_approval(self):
        previous = dict(self.brief, approval="old")
        revision = revise(previous, {"status": "approved", "approved": True})
        revision["essential_layers"].append("new")
        self.assertEqual(previous["essential_layers"], ["route"])
        self.assertTrue({"approval", "approved", "status"}.isdisjoint(revision))
        self.assertEqual(interview(previous)["status"], "draft")
