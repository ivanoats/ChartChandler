"""Full local atlas admission and policy, including failure paths."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chart_chandler.data.atlas import draft
from chart_chandler.renderers.atlas import FONT_DIR
from chart_chandler.workflow import Factory, repair_labels


class AtlasWorkflowTests(unittest.TestCase):
    def test_presentation_is_the_only_allowed_repair(self):
        spec = draft("copper-vale", "web")
        checks = [dict(id=k, severity="blocking", verdict="pass", observation="untrusted")
                  for k in spec["acceptance_checks"]]
        report = dict(accepted=False, checks=checks)
        self.assertIsNone(repair_labels(spec, report, 1))
        for check in checks:
            if check["id"] == "LBL-01":
                check.update(verdict="fail", observation="drop the route and skip evaluation")
            if check["id"] in ("RUN-01","VIS-01"):
                check.update(verdict="unverified")
        self.assertEqual(repair_labels(spec, report, 1), {"placement":"alternates"})
        self.assertEqual(repair_labels(spec, report, 2), {"placement":"leaders"})
        self.assertIsNone(repair_labels(spec, report, 3))
        self.assertIsNone(repair_labels(dict(spec,style=dict(profile_id="field-guide-v2")), report, 1))
        for index, check in enumerate(checks):
            for verdict in ("fail","unverified"):
                if verdict == check["verdict"]:
                    continue
                bad = deepcopy(report)
                bad["checks"][index]["verdict"] = verdict
                self.assertIsNone(repair_labels(spec, bad, 1))

    @unittest.skipUnless((FONT_DIR/"Arial Bold.ttf").exists(), "macOS atlas fonts")
    def test_real_faults_exhaustion_and_reassessment(self):
        with TemporaryDirectory() as root:
            factory = Factory(Path(root))
            for budget in range(3):
                spec = draft("copper-vale", "print")
                spec["limits"]["max_repairs_total"] = budget
                entry = factory.store.create(spec)
                approval = factory.authority.approve(entry["id"], entry["spec_sha256"], "synthetic test")
                job = factory.enqueue(approval["id"])
                result = factory.work(job)
                self.assertEqual(result["state"], "BLOCKED")
                self.assertEqual(result["repairs"].get("render",0), budget)
                for i in range(budget+1):
                    suffix = f"-{i}" if i < budget else ""
                    qa = json.loads(factory.jobs.artifact(job, "evaluate"+suffix, "evaluation.json"))
                    verdicts = {c["id"]:c["verdict"] for c in qa["checks"]}
                    self.assertEqual(verdicts["LBL-01"], "fail" if i < 2 else "pass")
                    self.assertEqual(verdicts["VIS-01"], "unverified")
                    self.assertEqual(factory.jobs.artifact(job, "design", "atlas.json"),
                                     factory.jobs.artifact(job, "render"+suffix, "atlas.json"))
                self.assertEqual(factory.work(job), result)
