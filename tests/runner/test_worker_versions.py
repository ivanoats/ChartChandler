"""Checkpoint and manifest compatibility across the Phase 5 worker split."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from chart_chandler.contracts import digest
from chart_chandler.runner import Runner


# Recorded with the worker at 2cdf4a6. Each pin covers every manifest digest,
# stage identity and archived repair decision for the deterministic job below.
PINS = {
    "0.1": "79f75a6d2453448024232e04f00eeacb45e6358a0bef808d50f4354799cdd7c6",
    "factory-0.3.1": "03cd55234a1e88075b54bfce8b0ba117f1f25de5ba9053efc75495686da06491",
    "factory-0.3.1-pending": "d3ce096708989a750f9ef57c0f8be208a92265d2660e362fe68d801924666693",
    "factory-0.3.1-planned": "a2b04a7c6f28819a3dbabe04ea8629d761d2c2f998d61175618b998f44764edb",
    "factory-0.3.1-agents": "a18515e80bc67482f70ba4ebc6fa940a9b541ceff650466e5016b6b7c11fae64",
}


class Interrupted(BaseException):
    pass


class ReplayTests(TestCase):
    def test_reopen_historical_checkpoints(self):
        for version, expected in PINS.items():
            with self.subTest(version=version), TemporaryDirectory() as root:
                self.replay(Path(root), version, expected)

    def replay(self, root, version, expected):
        spec = dict(synthetic=True, acceptance_checks=["étiquette"],
                    limits=dict(max_cost_usd=0, max_runtime_seconds=120,
                                max_repairs_per_stage=2, max_repairs_total=5))
        worker = Runner(root)
        with patch("chart_chandler.runner.uuid4", return_value=UUID(int=1)):
            job = worker.enqueue(spec, dict(max_cost_usd=0), version=version)
        recording = version.endswith(("-planned", "-pending", "-agents"))
        pending = version.endswith("-pending")
        names = ["source", "design", "render", "evaluate"]
        if recording:
            names = ["source", "design", "selection", "render", "candidate", "evaluate", "evidence"]
        if version.endswith("-agents"):
            names.extend(["critique", "choice"])

        def evaluate(spec, inputs, output):
            passed = (inputs["render"] / "data").read_text() == "revised"
            return dict(version="0.1", accepted=passed, checks=[
                dict(id="étiquette", severity="blocking", verdict="pass" if passed else "fail",
                     observation="measured", expected="clear", evidence="map", tolerance="exact")])

        def write(spec, inputs, output, *, repair=None, history=None):
            (output / "data").write_text("revised" if repair or history else "first")

        stages = dict.fromkeys(names, write) | {"evaluate": evaluate}
        options = dict(verify=lambda *_: True, verify_evidence=lambda *_, **kw: True,
                       repair=lambda *_, **kw: {"position": "south"}, version=version)

        # Lose the lease immediately before the terminal transaction commits.
        event = worker._event

        def stop(db, job, state, detail):
            if state in ("ACCEPTED", "BLOCKED"):
                raise Interrupted
            event(db, job, state, detail)

        with patch.object(worker, "_event", stop), self.assertRaises(Interrupted):
            worker.run(job, stages, **options)
        with worker._transaction() as db:
            db.execute("UPDATE jobs SET expires=0")
            done = json.loads(worker._row(db, job)["done"])
        self.assertEqual(digest(done), expected)
        result = Runner(root).run(job, dict.fromkeys(names, self.fail), **options)
        self.assertEqual(result["state"], "BLOCKED" if recording else "PACKAGED")
        self.assertEqual(worker.events(job)[-1]["detail"], "independent checks incomplete or failed"
                         if recording else "immutable local bundle")
        self.assertEqual(result["repairs"], {} if pending else {"render": 1})
        self.assertEqual(list(result["outputs"]), list(done))
