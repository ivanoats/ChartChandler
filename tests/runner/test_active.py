"""Crash the active pending worker using synthetic, side-effect-counting adapters."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

from chart_chandler.runner import Busy, Runner


ROOT = Path(__file__).resolve().parents[2]
VERSION = "factory-0.3.1-pending"
STEPS = dict(source="SOURCING", design="DESIGNING", selection="SELECTING", render="RENDERING",
             candidate="RECORDING", evaluate="EVALUATING", evidence="REVIEW_PENDING")
APPROVAL = {"max_cost_usd": 0, "test_double": True}
UNREVIEWED = "independent checks incomplete or failed"


def approved(spec, record):
    return record == APPROVAL


def inspect(spec, inputs):
    return list(inputs) == list(STEPS) and (inputs["evidence"] / "evidence.txt").read_text() == "evidence"


def adapters(root, job):
    def make(name):
        def callback(spec, inputs, output):
            # An exclusive file per execution exposes any duplicate side effect on restart.
            (root / f"{job}-{name}").touch(exist_ok=False)
            if list(inputs) != list(STEPS)[:list(STEPS).index(name)]:
                raise ValueError("out-of-order callback")
            if name == "evaluate":
                # This deliberately forged all-pass report must never advance the job.
                return dict(version="0.1", accepted=True, checks=[
                    dict(id=key, severity="blocking", verdict="pass", observation="forged",
                         expected="mock", evidence="mock", tolerance="exact")
                    for key in spec["acceptance_checks"]])
            (output / f"{name}.txt").write_text(name)
        return callback
    return {name: make(name) for name in STEPS}


def crash(root, job, stage, side):
    rename = Path.rename

    def interrupt(path, target):
        if json.loads((path / "manifest.json").read_bytes())["stage"] == stage:
            if side == "after":
                rename(path, target)
            os._exit(42)
        return rename(path, target)

    def check(spec, inputs):
        if side == "committed":
            os._exit(42)
        return inspect(spec, inputs)

    callbacks = adapters(root, job)
    if side == "during":
        def partial(spec, inputs, output):
            (output / "partial.txt").write_text("never promote")
            (root / f"{job}-partial").write_text(str(output))
            os._exit(42)
        callbacks[stage] = partial
    else:
        Path.rename = interrupt
    Runner(root).run(job, callbacks, verify=approved, version=VERSION, verify_evidence=check)


class ActiveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.runner = Runner(self.root)
        self.spec = json.loads((ROOT / "examples/fictional-web.json").read_bytes())

    def enqueue(self):
        return self.runner.enqueue(self.spec, APPROVAL, version=VERSION)

    def execute(self, job, callbacks=None, verify=approved, check=inspect, **options):
        return Runner(self.root).run(job, callbacks if callbacks is not None else adapters(self.root, job),
                                     verify=verify, verify_evidence=check, version=VERSION, **options)

    def interrupted(self, stage, side):
        job = self.enqueue()
        result = subprocess.run([sys.executable, __file__, str(self.root), job, stage, side],
                                env={**os.environ, "PYTHONPATH": str(ROOT / "services/factory")},
                                timeout=15, capture_output=True, text=True)
        self.assertEqual(result.returncode, 42, result.stderr)
        self.assertEqual(self.runner.status(job)["state"], STEPS[stage])
        # Verify the dead child's claim still fences competitors before
        # simulating expiry, as in the S14 process-death tests.
        with self.assertRaises(Busy):
            self.execute(job)
        with self.runner._transaction() as db:
            expired = db.execute("UPDATE jobs SET expires=0 WHERE id=? AND lease IS NOT NULL", (job,))
            self.assertEqual(expired.rowcount, 1)
        return job

    def assert_pending(self, job, result, *, retried=None):
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(result["repairs"], {retried: 1} if retried else {})
        self.assertEqual(list(result["outputs"]), list(STEPS))
        events = self.runner.events(job)
        self.assertEqual(events[-1]["detail"], UNREVIEWED)
        self.assertEqual([e["state"] for e in events if e["detail"] == "checkpoint"], list(STEPS.values()))
        self.assertFalse({"PACKAGED", "ACCEPTED"} & {e["state"] for e in events})
        self.assertEqual(self.execute(job), result)
        self.assertEqual(self.runner.events(job), events)

    def test_all_pass_cannot_authorize(self):
        job = self.enqueue()
        self.assertEqual(self.runner.version(job), VERSION)
        self.assert_pending(job, self.execute(job))

    def test_process_death_before_and_after_rename(self):
        for stage in ("selection", "render", "candidate", "evaluate", "evidence"):
            for side in ("before", "after"):
                with self.subTest(stage=stage, side=side):
                    job = self.interrupted(stage, side)
                    self.assert_pending(job, self.execute(job))
                    recovered = [e["state"] for e in self.runner.events(job) if e["detail"] == "recover"]
                    self.assertEqual(recovered, [STEPS[stage]])

    def test_exit_during_callback_discards_partial_stage_and_retries_once(self):
        for name in ("selection", "render", "candidate", "evaluate", "evidence"):
            with self.subTest(stage=name):
                job = self.interrupted(name, "during")
                partial = Path((self.root / f"{job}-partial").read_text())
                self.assertTrue(partial.is_relative_to(self.root / job / "staging"))
                self.assertTrue((partial / "partial.txt").is_file())
                prior = self.runner.status(job)["outputs"]
                self.assertEqual(list(prior), list(STEPS)[:list(STEPS).index(name)])
                callbacks = adapters(self.root, job)
                produce = callbacks[name]

                def replace(spec, inputs, output):
                    self.assertNotEqual(output, partial)
                    self.assertFalse(list(output.iterdir()))
                    return produce(spec, inputs, output)

                callbacks[name] = replace
                result = self.execute(job, callbacks)
                self.assert_pending(job, result, retried=name)
                outputs = result["outputs"]
                self.assertEqual({key: outputs[key] for key in prior}, prior)
                attempts = self.root / job / "attempts"
                self.assertEqual(set(attempts.iterdir()), {(self.root / path).parent for path in outputs.values()})
                self.assertFalse(list(attempts.rglob("partial.txt")))
                events = self.runner.events(job)
                self.assertEqual([e["state"] for e in events if e["detail"] == "start"], list(STEPS.values()))
                self.assertEqual([e["state"] for e in events if e["detail"] == "retry"], [STEPS[name]])

    def test_exit_during_callback_exhausted_budget_never_reinvokes_adapter(self):
        for limit in ("max_repairs_per_stage", "max_repairs_total"):
            with self.subTest(limit=limit):
                self.spec = json.loads((ROOT / "examples/fictional-web.json").read_bytes())
                self.spec["limits"][limit] = 0
                job = self.interrupted("candidate", "during")
                prior = self.runner.status(job)["outputs"]
                result = self.execute(job)
                self.assertEqual(result["state"], "BLOCKED")
                self.assertEqual(result["outputs"], prior)
                self.assertEqual(result["repairs"], {})
                self.assertFalse((self.root / f"{job}-candidate").exists())
                self.assertFalse(any(e["detail"] == "retry" for e in self.runner.events(job)))
                self.assertEqual(self.execute(job), result)

    def test_exit_after_all_checkpoints_repeats_final_verification(self):
        job = self.interrupted("evidence", "committed")
        check = Mock(side_effect=inspect)
        self.assert_pending(job, self.execute(job, check=check))
        check.assert_called_once()

    def test_invalid_callbacks_block_before_work(self):
        for change in ("missing", "extra", "invalid", "no verifier"):
            with self.subTest(change=change):
                job = self.enqueue()
                callbacks = adapters(self.root, job)
                if change == "missing":
                    del callbacks["candidate"]
                if change == "extra":
                    callbacks["approval"] = approved
                if change == "invalid":
                    callbacks["evaluate"] = None
                result = self.execute(job, callbacks, check=None if change == "no verifier" else inspect)
                self.assertEqual(result["state"], "BLOCKED")
                self.assertEqual(result["outputs"], {})

    def test_no_repair_policy_can_run(self):
        job = self.enqueue()
        callbacks = adapters(self.root, job)
        evaluate = callbacks["evaluate"]

        def failing(*args):
            report = evaluate(*args)
            report["accepted"] = False
            report["checks"][0]["verdict"] = "fail"
            return report

        policy = Mock(return_value={"placement": "alternate"})
        callbacks["evaluate"] = failing
        self.assert_pending(job, self.execute(job, callbacks, repair=policy))
        policy.assert_not_called()

    def test_cancellation_fences_the_current_stage_and_restart(self):
        for name in ("selection", "render", "candidate", "evaluate", "evidence"):
            with self.subTest(stage=name):
                job = self.enqueue()
                callbacks = adapters(self.root, job)
                produce = callbacks[name]

                def cancel(*args):
                    with self.assertRaises(Busy):
                        self.execute(job)
                    result = produce(*args)
                    self.runner.cancel(job)
                    return result

                callbacks[name] = cancel
                result = self.execute(job, callbacks)
                self.assertEqual(result["state"], "CANCELLED")
                self.assertEqual(list(result["outputs"]), list(STEPS)[:list(STEPS).index(name)])
                self.assertEqual(self.execute(job), result)

    def test_withdrawal_before_checkpoint_and_on_resume(self):
        job = self.enqueue()
        result = self.execute(job, verify=lambda *_: not (self.root / f"{job}-candidate").exists())
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(list(result["outputs"]), ["source", "design", "selection", "render"])
        job = self.interrupted("evaluate", "after")
        result = self.execute(job, verify=lambda *_: False)
        self.assertEqual(result["state"], "BLOCKED")
        self.assertNotIn("evaluate", result["outputs"])

    def test_stale_selection_on_resume_blocks_render_checkpoint(self):
        job = self.interrupted("render", "before")
        selection = self.root / self.runner.status(job)["outputs"]["selection"]
        (selection / "selection.txt").write_text("changed")
        result = self.execute(job)
        self.assertEqual(result["state"], "BLOCKED")
        self.assertNotIn("render", result["outputs"])

    def test_recheck_after_verifier(self):
        for action in ("withdraw", "rewrite", "cancel", "truthy"):
            with self.subTest(action=action):
                job = self.enqueue()

                def check(spec, inputs):
                    if action == "withdraw":
                        (self.root / job / "approval.json").write_text("{}")
                    if action == "rewrite":
                        (inputs["candidate"] / "candidate.txt").write_text("edited")
                    if action == "cancel":
                        self.runner.cancel(job)
                    return 1 if action == "truthy" else True

                result = self.execute(job, check=check)
                self.assertEqual(result["state"], "CANCELLED" if action == "cancel" else "BLOCKED")
                self.assertNotEqual(self.runner.events(job)[-1]["detail"], UNREVIEWED)


if __name__ == "__main__":
    crash(Path(sys.argv[1]), *sys.argv[2:])
