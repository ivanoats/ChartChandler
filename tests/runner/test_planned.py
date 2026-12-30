"""The proposal worker must bind all four archived checkpoints across repairs."""
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.runner import Runner, PLANNED_VERSION, PENDING_STAGES
from chart_chandler.workflow import repair_labels


class Interrupted(BaseException):
    pass


class PlannedRecovery(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.runner = Runner(self.root)
        self.spec = dict(synthetic=True, style=dict(profile_id="atlas-survey-v1"), acceptance_checks=["LBL-01"],
                         limits=dict(max_cost_usd=0, max_runtime_seconds=120, max_repairs_per_stage=2, max_repairs_total=5))
        self.job = self.runner.enqueue(self.spec, dict(max_cost_usd=0), version=PLANNED_VERSION)
        self.rendered, self.checked = [], []

    def callbacks(self):
        def stage(name):
            def callback(spec, inputs, output, *, repair=None):
                if name == "evaluate":
                    verdict = "fail" if len(self.rendered) < 3 else "pass"
                    return dict(version="0.1", accepted=verdict=="pass", checks=[
                        dict(id="LBL-01", severity="blocking", verdict=verdict, observation="measured",
                             expected="clear", evidence="candidate", tolerance="exact")])
                if name == "render":
                    self.rendered.append(repair)
                (output/name).write_text(str(len(self.rendered)))
            return callback
        return {name:stage(name) for name in PENDING_STAGES}

    def run_job(self, verify=None):
        def inspect(spec, inputs):
            versions = [(inputs[k]/k).read_text() for k in ("render","candidate","evidence")]
            self.checked.append(versions[0])
            return len(set(versions)) == 1
        return self.runner.run(self.job, self.callbacks(), version=PLANNED_VERSION,
                               verify=lambda *_: True, repair=repair_labels, verify_evidence=verify or inspect)

    def interrupt(self):
        schedule = self.runner._schedule_repair
        def stop(*args):
            schedule(*args)
            raise Interrupted
        with patch.object(self.runner, "_schedule_repair", stop), self.assertRaises(Interrupted):
            self.run_job()
        with sqlite3.connect(self.runner.path) as db:
            db.execute("UPDATE jobs SET expires=0")
        self.runner = Runner(self.root)

    def test_resume_keeps_attempts_and_never_promotes_even_a_forged_pass(self):
        self.interrupt()
        status = self.run_job()
        self.assertEqual(self.rendered, [None, {"placement":"alternates"}, {"placement":"leaders"}])
        self.assertEqual(status["repairs"], {"render":2})
        self.assertEqual(status["state"], "BLOCKED")
        self.assertEqual(self.checked, ["1","1","2","1","2","3"])
        for index in range(2):
            for stage in ("render","candidate","evaluate","evidence"):
                self.assertIn(f"{stage}-{index}",status["outputs"])
        self.assertEqual(self.run_job(),status)

    def test_relinked_placement_decision_stops_before_new_render(self):
        self.interrupt()
        with sqlite3.connect(self.runner.path) as db:
            done = json.loads(db.execute("SELECT done FROM jobs").fetchone()[0])
            done["evaluate-0"]["decision"]["overrides"]["placement"] = "leaders"
            db.execute("UPDATE jobs SET done=?", (json.dumps(done),))
        self.assertEqual(self.run_job()["state"], "BLOCKED")
        self.assertEqual(self.rendered, [None])

    def test_changed_archive_or_unverified_report_stops_before_new_render(self):
        self.interrupt()
        outputs = self.runner.status(self.job)["outputs"]
        (self.root/outputs["evidence-0"]/"evidence").write_text("tampered")
        self.assertEqual(self.run_job()["state"], "BLOCKED")
        self.assertEqual(self.rendered, [None])

    def test_failed_verification_prevents_repair(self):
        self.assertEqual(self.run_job(lambda *_:False)["state"], "BLOCKED")
        self.assertEqual(self.rendered, [None])
