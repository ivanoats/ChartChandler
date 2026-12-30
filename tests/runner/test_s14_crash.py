"""S14 process exits in a planned job with two placement repairs.

Each trial starts from the same queued bytes and job ID as the control.
Only an unfinished callback may be invoked again. Verification is read-only
and must run again before any repair or final review stop.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from chart_chandler.runner import PLANNED_VERSION, Runner


COMMON = ("source", "design", "selection")
ROUND = ("render", "candidate", "evaluate", "evidence")
STAGES = COMMON + ROUND
PLACEMENTS = ("preferred", "alternates", "leaders")
ORDER = [*COMMON, *(f"{stage}-{i}" for i in range(3) for stage in ROUND)]
STOP = "independent checks incomplete or failed"
APPROVAL = dict(max_cost_usd=0, test_double=True)
SPEC = dict(synthetic=True, acceptance_checks=["LBL-01"],
            limits=dict(max_cost_usd=0, max_runtime_seconds=1200,
                        max_repairs_per_stage=2, max_repairs_total=5))


def repair(spec, report, number):
    return {"placement": PLACEMENTS[number]}


def execute(worker, job, fault=None):
    root = worker.runs

    def callback(stage):
        expected_inputs = STAGES[:STAGES.index(stage)]

        def produce(spec, inputs, output, *, repair=None):
            if tuple(inputs) != expected_inputs:
                raise ValueError("skipped prerequisite")
            label = stage
            if stage in ROUND:
                if stage == "render":
                    index = PLACEMENTS.index(repair["placement"]) if repair else 0
                else:
                    index = int((inputs["render"] / "label").read_text().split("-")[1])
                label = f"{stage}-{index}"
            worker.label = label
            with (root / "calls").open("a") as stream:
                print(label, file=stream)
            if fault == (label, "partial"):
                (output / "partial").write_text("staging only")
                os._exit(42)
            # A second completed invocation for a single logical output is a fault.
            (root / label).touch(exist_ok=False)
            (output / "label").write_text(label)
            if stage == "evaluate":
                passed = index == 2
                return dict(version="0.1", accepted=passed, checks=[
                    dict(id="LBL-01", severity="blocking", verdict="pass" if passed else "fail",
                         observation=label, expected="clear", evidence="label", tolerance="exact")])
        return produce

    def inspect(spec, inputs):
        with (root / "checks").open("a") as stream:
            print((inputs["evidence"] / "label").read_text(), file=stream)
        names = [(inputs[key] / "label").read_text() for key in ROUND]
        return names in [ORDER[i:i+4] for i in (3, 7, 11)]

    return worker.run(job, {stage: callback(stage) for stage in STAGES},
                      version=PLANNED_VERSION, verify=lambda spec, approval: spec == SPEC and approval == APPROVAL,
                      verify_evidence=inspect, repair=repair)


def crash(root, job, target, side):
    class InterruptedRunner(Runner):
        label = None
        committing = None

        def _work(self, *args):
            if side == "claim":
                os._exit(42)
            return super()._work(*args)

        @contextmanager
        def _transaction(self):
            with super()._transaction() as db:
                yield db
            if self.committing is db:
                os._exit(42)

        def _event(self, db, identifier, state, detail):
            super()._event(db, identifier, state, detail)
            if self.label == target:
                if side == "before-" + detail:
                    os._exit(42)
                if side == "after-" + detail:
                    self.committing = db

    worker = InterruptedRunner(root)
    rename = Path.rename

    def interrupt(path, dest):
        if worker.label == target and side == "before-rename":
            os._exit(42)
        result = rename(path, dest)
        if worker.label == target and side == "after-rename":
            os._exit(42)
        return result

    Path.rename = interrupt
    execute(worker, job, (target, side))


def tree(folder):
    return {str(p.relative_to(folder)): sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


class PlannedCrashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(TemporaryDirectory())).resolve()
        queue = Runner(cls.root / "queued")
        cls.job = queue.enqueue(SPEC, APPROVAL, version=PLANNED_VERSION)
        cls.clean = Runner(shutil.copytree(queue.runs, cls.root / "clean"))
        cls.control = execute(cls.clean, cls.job)
        cls.checkpoints = cls.ledger(cls.clean)["done"]
        cls.hashes = tree(cls.clean.runs / cls.job / "attempts")

    @classmethod
    def ledger(cls, runner):
        with runner._transaction() as db:
            return dict(runner._row(db, cls.job))

    def interrupted(self, target, side):
        root = shutil.copytree(self.root / "queued", self.root / f"{target}-{side}")
        source = Path(__file__).resolve().parents[2] / "services/factory"
        result = subprocess.run([sys.executable, "-S", __file__, "--crash", str(root), self.job, target, side],
                                env={**os.environ, "PYTHONPATH": str(source)},
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 42, result.stderr)
        worker = Runner(root)
        # The child is dead. Advance just its lease, preserving deadlines and the crash journal.
        with worker._transaction() as db:
            db.execute("UPDATE jobs SET expires=0 WHERE id=? AND lease IS NOT NULL", (self.job,))
        return worker

    def assert_recovered(self, worker, target, side):
        row = self.ledger(worker)
        count = ORDER.index(target) + int(side not in {"before-rename", "after-rename", "partial", "claim"})
        self.assertEqual(len(json.loads(row["done"])), count)
        intent = side.endswith("-rename")
        self.assertEqual(row["pending"] is not None, intent)
        if intent:
            item = json.loads(row["pending"])
            self.assertIn(item["manifest"], {v["manifest"] for v in json.loads(self.checkpoints).values()})
            base = worker.runs / self.job
            self.assertEqual((base / "staging" / item["temp"]).exists(), side == "before-rename")
            self.assertEqual((base / "attempts" / item["key"]).exists(), side == "after-rename")
        if side in ("before-repair", "after-repair"):
            i = int(target[-1])
            self.assertEqual(json.loads(row["repairs"]).get("render", 0), i + (side == "after-repair"))
            self.assertEqual(f"evidence-{i}" in json.loads(row["done"]), side == "after-repair")
        before = worker.events(self.job)
        checks = worker.runs / "checks"
        prior_checks = checks.read_text().splitlines() if checks.exists() else []
        result = execute(worker, self.job)
        charges = {"render": 2}
        calls = list(ORDER)
        if side == "partial":
            calls.insert(count, target)
            charges[target.split("-")[0]] = 1
        self.assertEqual(result, dict(self.control, repairs=charges))
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(list(result["outputs"]), ORDER[:-4] + list(ROUND))
        self.assertEqual((worker.runs / "calls").read_text().splitlines(), calls)
        final_checks = checks.read_text().splitlines()
        if side != "after-" + STOP:
            self.assertEqual(final_checks[len(prior_checks):][-3:], ["evidence-0", "evidence-1", "evidence-2"])
        row = self.ledger(worker)
        self.assertIsNone(row["pending"])
        self.assertIsNone(row["lease"])
        self.assertEqual(row["done"], self.checkpoints)
        self.assertEqual(tree(worker.runs / self.job / "attempts"), self.hashes)
        events = worker.events(self.job)
        details = [(e["state"], e["detail"]) for e in events]
        expected = [(e["state"], e["detail"]) for e in self.clean.events(self.job)]
        self.assertEqual(events[:len(before)], before)
        if side != "after-" + STOP:
            marker = "recover" if intent else "retry" if side == "partial" else "resume"
            expected.insert(len(before), (before[-1]["state"], marker))
        self.assertEqual(details, expected)
        self.assertEqual(details[-1], ("BLOCKED", STOP))
        # Reconcile the same trace the owner-review reader will consume. A
        # between-stage resume or a retry alone cannot serve as a clean run.
        from chart_chandler.runner.review_inputs import _trace
        with worker._transaction() as db:
            recovered, _ = _trace(db, self.job, result["outputs"], SPEC["limits"], charges)
        self.assertIs(recovered, True if intent else False if side == "after-" + STOP else None)
        self.assertEqual(execute(Runner(worker.runs), self.job), result)
        self.assertEqual(worker.events(self.job), events)

    def test_claim_before_first_callback(self):
        self.assert_recovered(self.interrupted("source", "claim"), "source", "claim")

    def test_every_rename_and_committed_checkpoint(self):
        for target in ORDER:
            for side in ("before-rename", "after-rename", "after-checkpoint"):
                with self.subTest(target=target, side=side):
                    self.assert_recovered(self.interrupted(target, side), target, side)

    def test_both_sides_of_repair_and_final_stop(self):
        for target, detail in (("evidence-0", "repair"), ("evidence-1", "repair"), ("evidence-2", STOP)):
            for side in ("before-" + detail, "after-" + detail):
                with self.subTest(target=target, side=side):
                    self.assert_recovered(self.interrupted(target, side), target, side)

    def test_retry_only_the_incomplete_callback(self):
        for target in ("selection", "candidate-1", "evaluate-2", "evidence-2"):
            with self.subTest(target=target):
                self.assert_recovered(self.interrupted(target, "partial"), target, "partial")

    def test_third_render_has_no_retry_after_two_repairs(self):
        worker = self.interrupted("render-2", "partial")
        before = self.ledger(worker)
        self.assertEqual(json.loads(before["repairs"]), {"render": 2})
        result = execute(worker, self.job)
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(worker.events(self.job)[-1]["detail"], "Blocked")
        self.assertEqual(self.ledger(worker)["done"], before["done"])
        self.assertEqual((worker.runs / "calls").read_text().splitlines(), ORDER[:-3])
        self.assertFalse(list((worker.runs / self.job / "attempts").rglob("partial")))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--crash"]:
        crash(Path(sys.argv[2]), *sys.argv[3:])
    else:
        unittest.main()
