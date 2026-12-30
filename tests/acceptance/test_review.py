"""Simulated owner decisions use invented records only, never a real candidate."""
from copy import deepcopy
from datetime import datetime, timezone
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from chart_chandler.evaluate.review import assess, template


class OwnerReviewTests(unittest.TestCase):
    def setUp(self):
        self.report = {"version": "0.1", "accepted": False, "checks": [
            dict(id=key, severity="blocking", evidence="simulated", observation="simulated",
                 tolerance="exact", expected="controlled", verdict="unverified" if key == "VIS-01" else "pass")
            for key in ("RUN-01", "GEO-02", "GEO-03", "VIS-01")]}
        self.jobs = [
            dict(id=f"{i:032x}", medium="print" if i < 2 else "web", render_key="f"*64,
                 render_manifest_sha256=f"{i:064x}", run_sha256="0"*64,
                 artifacts={"test-only": "a"*64}) for i in range(4)]
        self.fresh = self.enterContext(patch("chart_chandler.evaluate.review.compare_benchmarks",
                                             return_value=self.report))
        self.enterContext(patch("chart_chandler.evaluate.review._binding",
                                return_value=(self.jobs, datetime(2000, 1, 1, tzinfo=timezone.utc))))
        self.blank = template("fake-print", "fake-web")
        self.form = deepcopy(self.blank)
        self.form.update(reviewer="Synthetic test double", owner_decision="approve",
                         reviewed_at="2001-01-01T09:15:00-07:00")
        for key in self.form["evidence"]:
            self.form["evidence"][key] = f"Simulated {key} inspection"
        for item in self.form["dimensions"].values():
            item.update(score=2, notes="Simulated observation", remedy="Simulated remedy")

    def test_unsigned_by_default(self):
        self.assertFalse(self.blank["reviewer"] or self.blank["owner_decision"] or self.blank["reviewed_at"])
        self.assertTrue(all(v["score"] is None for v in self.blank["dimensions"].values()))
        self.assertEqual(assess("fake-print", "fake-web", self.blank), self.report)
        self.assertEqual(self.fresh.call_count, 2)

    def test_separate_assessment_never_mutates_original(self):
        original = deepcopy(self.report)
        result = assess("fake-print", "fake-web", self.form)
        self.assertTrue(result["accepted"])
        self.assertEqual(original, self.report)
        self.assertEqual(self.fresh.call_count, 2)

    def test_owner_and_time_required(self):
        for field, value in [("reviewer", "  "), ("owner_decision", True), ("owner_decision", "reject"),
                             ("owner_decision", ""), ("reviewed_at", "never"),
                             ("reviewed_at", "2001-01-01T12:00:00"), ("reviewed_at", "1999-01-01T12:00:00Z"),
                             ("reviewed_at", "9999-01-01T12:00:00Z")]:
            with self.subTest(field=field, value=value):
                self.assertFalse(assess(None, None, dict(self.form, **{field:value}))["accepted"])

    def test_changed_evidence_or_checkpoint(self):
        for i in range(4):
            for field in ("id", "render_manifest_sha256", "run_sha256", "render_key", "artifacts"):
                with self.subTest(i=i, field=field):
                    candidate = deepcopy(self.form)
                    candidate["jobs"][i][field] = "tampered"
                    self.assertFalse(assess(None, None, candidate)["accepted"])
        self.report["checks"][0]["observation"] = "different measured evidence"
        self.assertFalse(assess(None, None, self.form)["accepted"])

    def test_automated_failure_blocks_owner_decision(self):
        for verdict in ("fail", "unverified"):
            self.report["checks"][0]["verdict"] = verdict
            with self.assertRaises(ValueError):
                template(None, None)
            self.assertFalse(assess(None, None, self.form)["accepted"])

    def test_required_observations_and_dimensions(self):
        for field in ("evidence", "dimensions"):
            for key in self.form[field]:
                with self.subTest(field=field, key=key):
                    candidate = deepcopy(self.form)
                    candidate[field].pop(key)
                    self.assertFalse(assess(None, None, candidate)["accepted"])
                    candidate = deepcopy(self.form)
                    if field == "evidence":
                        candidate[field][key] = " "
                    else:
                        candidate[field][key]["notes"] = ""
                    self.assertFalse(assess(None, None, candidate)["accepted"])

    def test_disallow_forgiving_bad_scores_or_unexplained_omissions(self):
        for score in (True, 1.0, "2", "n/a", -1, 3, 0, None):
            with self.subTest(score=score):
                candidate = deepcopy(self.form)
                candidate["dimensions"]["edge_matching"]["score"] = score
                self.assertFalse(assess(None, None, candidate)["accepted"])
        terrain = self.form["dimensions"]["terrain_contrast"]
        terrain.update(score="n/a", notes="n/a")
        self.assertFalse(assess(None, None, self.form)["accepted"])
        terrain["notes"] = "This fixture has no relief or terrain layer"
        self.assertTrue(assess(None, None, self.form)["accepted"])

    def test_mean_and_remedy(self):
        rows = self.form["dimensions"]
        rows["terrain_contrast"].update(score="n/a", notes="No terrain included")
        scored = [row for row in rows.values() if row["score"] != "n/a"]
        for row in scored[:4]:
            row["score"] = 1
        self.assertTrue(assess(None, None, self.form)["accepted"])  # Exactly 1.5
        scored[4]["score"] = 1
        self.assertFalse(assess(None, None, self.form)["accepted"])
        scored[4]["score"] = 2
        scored[0]["remedy"] = ""
        self.assertFalse(assess(None, None, self.form)["accepted"])


@unittest.skipUnless(os.getenv("CHART_PRINT_RUNS") and os.getenv("CHART_WEB_RUNS"),
                     "Set CHART_PRINT_RUNS and CHART_WEB_RUNS to verify the unsigned form")
class LiveFormTests(unittest.TestCase):
    def test_blank_form_is_bound_and_never_authorizes(self):
        dirs = (Path(os.environ["CHART_PRINT_RUNS"]), Path(os.environ["CHART_WEB_RUNS"]))
        form = template(*dirs)
        self.assertEqual(len(form["jobs"]), 4)
        self.assertEqual(len(set(j["id"] for j in form["jobs"])), 4)
        for job in form["jobs"]:
            self.assertTrue(job["artifacts"])
            self.assertEqual(len(job["render_manifest_sha256"]), 64)
        self.assertFalse(assess(*dirs, form)["accepted"])
