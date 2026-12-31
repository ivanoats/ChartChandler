"""Durability and acceptance tests for presentation-only repair using test doubles."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock

from chart_chandler.runner import Runner, TransientError

ROOT = Path(__file__).resolve().parents[2]
LEASE = 3  # A shorter lease can lapse before the planned crash on a busy machine.
APPROVAL = {"test_double": "verified locally", "max_cost_usd": 0}


def verify(spec, approval):
    return approval == APPROVAL


def plan(spec, inputs, output):
    (output / "plan").write_text("unchanged")


def render(spec, inputs, output, *, repair=None):
    if set(inputs) != {"source", "design"}:
        raise ValueError("Superseded output leaked to renderer")
    (output / "map").write_text(str(repair["placement"] if repair else 0))


def check(key, verdict):
    return dict(id=key, severity="blocking", verdict=verdict, observation="test double",
                expected="inside map", evidence="map", tolerance="none")


def evaluate(spec, inputs, output):
    if set(inputs) != {"source", "design", "render"}:
        raise ValueError("Superseded output leaked to evaluator")
    passed = (inputs["render"] / "map").read_text() != "0"
    return dict(version="0.1", accepted=passed, checks=[check("label", "pass" if passed else "fail")])


def repair(spec, report, number):
    return {"placement": number}


def rejected(*args):
    return dict(version="0.1", accepted=False, checks=[check("label", "fail")])


def crash(root, job, moment):
    worker = Runner(root, lease_seconds=LEASE)
    original = Path.rename

    def crash_at_rename(path, dest):
        if (path / "artifacts" / "map").exists() and (path / "artifacts" / "map").read_text() == "1":
            if moment == "after":
                original(path, dest)
            os._exit(42)
        return original(path, dest)

    def track(spec, inputs, output, *, repair=None):
        if repair:
            (root / "rendered").touch(exist_ok=False)
            if moment == "scheduled":
                os._exit(42)
        render(spec, inputs, output, repair=repair)

    Path.rename = crash_at_rename
    worker.run(job, dict(source=plan, design=plan, render=track, evaluate=evaluate),
               verify=verify, repair=repair)


class RepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = json.loads((ROOT / "examples/synthetic-print.json").read_bytes())
        self.spec["acceptance_checks"] = ["label"]
        self.worker = Runner(self.root)
        self.stages = dict(source=plan, design=plan, render=render, evaluate=evaluate)

    def start(self, policy=repair, verifier=verify):
        self.job = self.worker.enqueue(self.spec, APPROVAL)
        return self.worker.run(self.job, self.stages, verify=verifier, repair=policy)

    def test_repairs_render_only_and_rechecks_independently(self):
        self.stages = {name: Mock(wraps=fn) for name, fn in self.stages.items()}
        policy = Mock(wraps=repair)
        result = self.start(policy)
        self.assertEqual(result["state"], "PACKAGED")
        self.assertEqual([fn.call_count for fn in self.stages.values()], [1, 1, 2, 2])
        policy.assert_called_once_with(self.spec, rejected(), 1)
        self.assertEqual(result["repairs"], {"render": 1})
        decision, = result["decisions"]
        self.assertEqual(decision["round"], 1)
        self.assertEqual(decision["overrides"], {"placement": 1})
        self.assertEqual(decision["failures"], ["label"])
        self.assertEqual(self.worker.artifact(self.job, "render-0", "map"), b"0")
        self.assertEqual(self.worker.artifact(self.job, "render", "map"), b"1")
        self.assertEqual(json.loads(self.worker.artifact(self.job, "evaluate-0", "evaluation.json")), rejected())
        self.assertTrue(json.loads(self.worker.artifact(self.job, "evaluate", "evaluation.json"))["accepted"])
        self.assertEqual(len(set(result["outputs"].values())), 6)
        events = self.worker.events(self.job)
        self.assertEqual([e["detail"] for e in events].count("repair"), 1)
        self.assertEqual(Runner(self.root).run(self.job, {}, verify=verify), result)
        self.assertEqual(self.worker.events(self.job), events)

    def test_unsupported_and_malformed_failures_keep_original(self):
        for policy in [None, lambda *a: None, lambda *a: {}, lambda *a: ["untrusted"],
                       lambda *a: {"x": float("nan")}]:
            result = self.start(policy)
            self.assertEqual(result["state"], "BLOCKED")
            self.assertFalse(result["repairs"])
            self.assertNotIn("decisions", result)
            self.assertIn("evaluate", result["outputs"])

    def test_do_not_run_policy_for_ambiguous_or_nonblocking_reports(self):
        for mutation in [
            lambda r: r.update(accepted=True),
            lambda r: r["checks"].append(check("label", "pass")),
            lambda r: r["checks"][0].update(severity="advisory"),
            lambda r: r["checks"][0].update(verdict="unverified"),
            lambda r: r["checks"][0].update(evidence=" "),
            lambda r: r["checks"][0].update(id="other"),
            lambda r: r["checks"].clear(),
        ]:
            report = rejected()
            mutation(report)
            self.stages["evaluate"] = lambda *a: report
            policy = Mock(wraps=repair)
            self.assertEqual(self.start(policy)["state"], "BLOCKED")
            policy.assert_not_called()

    def test_repair_cannot_clear_a_missing_or_unverified_check(self):
        for verdict in ("absent", "unverified"):
            original = rejected()
            original["checks"].append(check("human", "unverified"))
            after = dict(version="0.1", accepted=True, checks=[check("label", "pass")])
            if verdict != "absent":
                after["checks"].append(check("human", verdict))
            self.stages["evaluate"] = Mock(side_effect=[original, after])
            result = self.start()
            self.assertEqual(result["state"], "BLOCKED")
            self.assertEqual(result["repairs"], {"render": 1})
            self.assertNotIn("ACCEPTED", {e["state"] for e in self.worker.events(self.job)})

    def test_budgets_and_repeating_a_decision_stop_repairs(self):
        self.stages["evaluate"] = rejected
        for per_stage, total, count in [(0, 5, 0), (2, 0, 0), (2, 1, 1), (50, 50, 2)]:
            self.spec["limits"].update(max_repairs_per_stage=per_stage, max_repairs_total=total)
            policy = Mock(wraps=repair)
            result = self.start(policy)
            self.assertEqual(result["state"], "BLOCKED")
            self.assertEqual(policy.call_count, count)
            self.assertEqual(result["repairs"].get("render", 0), count)
            self.assertEqual(len(result["outputs"]), 4 + 2*count)
            self.assertEqual(self.worker.artifact(self.job, "render", "map"), str(count).encode())
        result = self.start(lambda *a: {"placement": 1})
        self.assertEqual(result["repairs"], {"render": 1})
        self.assertEqual(result["state"], "BLOCKED")

    def test_transient_retries_consume_same_stage_and_global_budget(self):
        for stage, cap in [("source", 1), ("render", 5)]:
            def retry_once(*args, **kwargs):
                if self.stages[stage].call_count == 1:
                    raise TransientError()
                (plan if stage == "source" else render)(*args, **kwargs)

            self.spec["limits"]["max_repairs_total"] = cap
            self.stages = dict(source=plan, design=plan, render=render, evaluate=rejected)
            self.stages[stage] = Mock(side_effect=retry_once)
            result = self.start()
            self.assertEqual(result["state"], "BLOCKED")
            self.assertEqual(result["repairs"], {stage: 1 if stage == "source" else 2})
            self.assertEqual(len(result.get("decisions", [])), 0 if stage == "source" else 1)

    def test_mutating_callback_context_cannot_change_replay(self):
        def malicious(spec, report, number):
            spec["limits"]["max_repairs_per_stage"] = 100
            spec["title"] = "mutated"
            report["accepted"] = True
            return {"placement": 1}

        def transient(spec, inputs, output, **kwargs):
            self.assertEqual(spec, self.spec)
            if kwargs:
                self.assertEqual(kwargs["repair"], {"placement": 1})
                if self.stages["render"].call_count == 2:
                    kwargs["repair"]["placement"] = 99
                    raise TransientError()
            render(spec, inputs, output, **kwargs)

        self.stages["render"] = Mock(side_effect=transient)
        result = self.start(malicious)
        self.assertEqual(result["state"], "PACKAGED")
        self.assertEqual(result["decisions"][0]["overrides"], {"placement": 1})
        self.assertEqual(result["repairs"], {"render": 2})
        self.assertEqual(json.loads(self.worker.artifact(self.job, "evaluate-0", "evaluation.json")), rejected())

    def test_revalidate_prior_artifacts_and_approval_before_repair(self):
        for fault in ["source", "design", "render", "evaluate", "withdrawn", "cancelled"]:
            allowed = True

            def mutate(*args):
                nonlocal allowed
                if fault == "withdrawn":
                    allowed = False
                elif fault == "cancelled":
                    self.worker.cancel(self.job)
                else:
                    name = {"render": "map", "evaluate": "evaluation.json"}.get(fault, "plan")
                    (self.root / self.worker.status(self.job)["outputs"][fault] / name).write_text("changed")
                return {"placement": 1}

            self.stages["render"] = Mock(wraps=render)
            result = self.start(mutate, lambda *a: allowed)
            self.assertEqual(result["state"], "CANCELLED" if fault == "cancelled" else "BLOCKED")
            self.assertEqual(self.stages["render"].call_count, 1)

    def test_crash_after_decision_and_around_rename(self):
        for moment in ("scheduled", "before", "after"):
            with self.subTest(moment=moment):
                job = self.worker.enqueue(self.spec, APPROVAL)
                env = {**os.environ, "PYTHONPATH": str(ROOT / "services/factory")}
                result = subprocess.run([sys.executable, __file__, str(self.root), job, moment],
                                        env=env, timeout=30)
                self.assertEqual(result.returncode, 42)
                (self.root / "rendered").unlink()
                self.assertEqual(self.worker.status(job)["repairs"], {"render": 1})
                time.sleep(LEASE + .05)
                policy = Mock(side_effect=AssertionError("unexpected policy replay"))
                revised = Mock(wraps=render)
                result = Runner(self.root).run(job, dict(render=revised, evaluate=evaluate),
                                               verify=verify, repair=policy)
                self.assertEqual(result["state"], "PACKAGED")
                self.assertEqual(self.worker.artifact(job, "render", "map"), b"1")
                self.assertEqual(result["repairs"], {"render": 1})
                self.assertEqual(revised.call_count, 1 if moment == "scheduled" else 0)
                policy.assert_not_called()


if __name__ == "__main__":
    crash(Path(sys.argv[1]), *sys.argv[2:])
