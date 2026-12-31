"""Agent stages in real print jobs. Saved answers and model doubles only."""
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import agent_records, cli, human_review, workflow
from chart_chandler.agents.answers import Replay, Saved
from chart_chandler.agents.job import Team
from chart_chandler.agents.proof import proof
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.runner import AGENT_VERSION, PENDING_STAGES, PLANNED_VERSION, Blocked, Runner
from chart_chandler.runner.review_inputs import _trace
from chart_chandler.workflow import Factory

IDENTITY = "TEST DOUBLE · synthetic test"
CRITIQUE = dict(verdict="concern", observation="Names crowd the ford", uncertainty="Small text", location="Center")
AGENT_STATES = {"CRITIQUING", "CHOOSING", "REPAIRING"}


class Double:
    """Answer by role. Log each reply, so that a second call for one request shows."""
    cost_usd = 0

    def __init__(self, action="leaders", name="double:v1", log=None):
        self.action, self.name, self.log, self.calls = action, name, log, []

    def answer(self, request, png, deadline):
        self.calls.append(digest(request))
        if self.log:
            with self.log.open("a") as stream:
                print(self.calls[-1], file=stream)
        identity = dict(provider="test-double", name=self.name, revision="a")
        return identity, CRITIQUE if request["role"] == "critic" else dict(action=self.action, reason="Less crowding.")


def factory_at(folder):
    return Factory(folder)


def approve(factory, medium=0, **answers):
    requirements = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
    spec = drafts(propose(requirements | answers))[medium]
    entry = factory.store.create(spec)
    return factory.authority.approve(entry["id"], digest(spec), IDENTITY)


def grant(factory, approval):
    return factory.approve_agents(approval["id"], IDENTITY, critic="double:v1", repair="double:v1")


def expire(root):
    with sqlite3.connect(root / "jobs.sqlite3") as db:
        db.execute("UPDATE jobs SET expires=0 WHERE lease IS NOT NULL")


def kill(root, job, stop, drawn=None):
    """Run a job and exit at the numbered step of an agent stage. Step 0 prepares the
    common starting point, just before the first agent stage. To save time, take every
    other stage from a finished copy of the same job."""
    seen, state = 0, None

    def step():
        nonlocal seen
        if state in AGENT_STATES:
            seen += 1
            if seen == stop:
                os._exit(42)

    class Watched(Runner):
        committing = None

        def _event(self, db, identifier, new, detail):
            nonlocal state
            super()._event(db, identifier, new, detail)
            state = new
            self.committing = db
            if stop == 0 and (new, detail) == ("REVIEW_PENDING", "checkpoint"):
                state = "prepared"
            step()

        @contextmanager
        def _transaction(self):
            with super()._transaction() as db:
                yield db
            if self.committing is db:
                self.committing = None
                if state == "prepared":
                    os._exit(42)
                step()

    class Model(Double):
        def answer(self, *args):
            step()
            return super().answer(*args)

    save, rename = Saved._save, Path.rename

    def saved(*args):
        save(*args)
        step()

    def moved(path, target):
        step()
        result = rename(path, target)
        step()
        return result

    factory = factory_at(root)
    factory.jobs = Watched(root)
    model = Model(log=root / "calls")
    with patch.object(Saved, "_save", saved), patch.object(Path, "rename", moved), (
            reuse(factory, drawn, job) if drawn else nullcontext()):
        factory.work(job, Team(model, model))


@contextmanager
def reuse(factory, drawn, job):
    """Copy the map stages from a finished job. Checks of the map itself run elsewhere."""
    done = factory_at(drawn).jobs
    outputs = done.status(job)["outputs"]
    spec, permit = (json.loads((done.runs / job / name).read_bytes()) for name in ("spec.json", "approval.json"))
    proposal = resolve(spec)

    def copy(stage):
        def run(spec, inputs, output, *, repair=None):
            first = not repair if stage == "render" else (
                json.loads((inputs["render"] / "run.json").read_bytes())["versions"]["placement"] == "preferred")
            folder = done.runs / outputs[stage + ("-0" if first else "")]
            if stage == "evaluate":
                return json.loads((folder / "evaluation.json").read_bytes())
            shutil.copytree(folder, output, dirs_exist_ok=True)
        return run

    def adapters(*_):
        return {stage: copy(stage) for stage in PENDING_STAGES}, lambda spec, inputs: True

    with (patch.object(workflow.benchmark, "adapters", adapters), patch.object(agent_records, "resolve", lambda _: proposal),
          patch.object(factory.authority, "verify_agents", lambda _, record: record == permit)):
        yield


class AgentJobTests(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.factory = factory_at(self.base / "runs")

    def read(self, job, stage, name):
        return json.loads(self.factory.jobs.artifact(job, stage, name + ".json"))

    def last(self, job):
        event = self.factory.jobs.events(job)[-1]
        return event["state"], event["detail"]

    def test_a_job_replays_a_detached_proof_through_to_human_review(self):
        approval = approve(self.factory)
        saved = Saved(Double(), self.base / "answers")
        detached = proof(self.factory, approval["id"], saved, saved, self.base / "proof")
        permit = grant(self.factory, approval)
        job = self.factory.enqueue(permit["id"])
        self.assertEqual(self.factory.jobs.version(job), AGENT_VERSION)
        replay = Replay(self.base / "answers")
        status = self.factory.work(job, Team(replay, replay))

        self.assertEqual((status["state"], status["repairs"]), ("BLOCKED", {"render": 1}))
        self.assertEqual(self.last(job), ("BLOCKED", "independent checks incomplete or failed"))
        self.assertEqual([d["overrides"] for d in status["decisions"]], [dict(placement="leaders")])
        records = [self.read(job, "choice" + suffix, "agent-run") for suffix in ("-0", "")]
        self.assertEqual([r["outcome"] for r in records], ["repair", "needs_human_review"])
        self.assertEqual([len(r["turns"]) for r in records], [3, 2])
        self.assertEqual([r["findings"] for r in records], [a["findings"] for a in detached["attempts"]])
        for record, suffix, attempt in zip(records, ("-0", ""), detached["attempts"]):
            self.assertEqual(record["approval_sha256"], digest(permit))
            self.assertEqual(record["run_sha256"], attempt["run_sha256"])
            self.assertEqual(record["qa_sha256"], attempt["qa_sha256"])
            self.assertEqual(digest(self.read(job, "render" + suffix, "run")), attempt["run_sha256"])
        self.assertEqual(records[0]["decision"]["action"], "leaders")
        self.assertEqual(self.factory.work(job, Team(replay, replay)), status)

        waiting = human_review.status(self.factory, job)
        self.assertEqual(waiting["state"], "AWAITING_REVIEW")
        packet = human_review.prepare(self.factory, job, self.base / "review")
        self.assertFalse(packet["can_approve"])

        spec, inputs = self.factory.store.get(approval["draft_id"])["spec"], {
            stage: self.factory.jobs.runs / status["outputs"][stage] for stage in PENDING_STAGES}
        advice = [self.read(job, stage, "advice") for stage in ("critique", "choice")]
        history = [dict(placement="leaders")]
        self.assertEqual(agent_records.manifest(spec, permit, inputs, history, *advice), records[1])
        looked = advice[0]
        renamed = [looked[0] | dict(model=looked[0]["model"] | dict(name="other:v1")), looked[1]]
        altered = [looked[0] | dict(answer=looked[0]["answer"] | dict(verdict="clear")), looked[1]]
        for wrong in (looked[:1], looked[::-1], looked + looked[:1], renamed, altered):
            with self.assertRaises(ValueError):
                agent_records.manifest(spec, permit, inputs, history, wrong, [])

        # A record that disagrees with the saved advice cannot reach a reviewer.
        path = self.factory.jobs.runs / status["outputs"]["choice"] / "agent-run.json"
        path.write_bytes(path.read_bytes().replace(b"needs_human_review", b"repair_limit"))
        with self.assertRaises(Blocked):
            human_review.status(self.factory, job)

    def test_agents_may_stop_and_never_repeat_a_placement(self):
        permit = grant(self.factory, approve(self.factory))
        for action in ("stop", "alternates"):
            job = self.factory.enqueue(permit["id"])
            model = Double(action)
            status = self.factory.work(job, Team(model, model))
            with self.subTest(action=action):
                self.assertEqual(status["state"], "BLOCKED")
                if action == "stop":
                    self.assertEqual(self.read(job, "choice", "agent-run")["outcome"], "stopped")
                    self.assertNotIn("decisions", status)
                    self.assertEqual(len(model.calls), 3)
                else:
                    self.assertEqual(status["decisions"][0]["overrides"], dict(placement="alternates"))
                self.assertEqual(len(set(model.calls)), len(model.calls))

    def test_missing_answers_and_other_models_stop_the_job(self):
        permit = grant(self.factory, approve(self.factory))
        empty = Replay(self.base / "nothing")
        for model, detail in ((empty, "MissingAnswer"), (Double(name="other:v1"), "ValueError")):
            job = self.factory.enqueue(permit["id"])
            with self.subTest(detail=detail):
                status = self.factory.work(job, Team(model, model))
                self.assertEqual(self.last(job), ("BLOCKED", detail))
                self.assertNotIn("choice", status["outputs"])

    def test_permissions_do_not_carry_over(self):
        approval = approve(self.factory)
        permit = grant(self.factory, approval)
        spec = self.factory.store.get(approval["draft_id"])["spec"]
        self.assertTrue(self.factory.authority.verify_agents(spec, permit))
        self.assertFalse(self.factory.authority.verify(spec, permit))
        self.assertFalse(self.factory.authority.verify_agents(spec, approval))
        self.assertFalse(self.factory.authority.verify_agents(spec, permit | dict(max_cost_usd=1)))
        with self.assertRaises(ValueError):
            self.factory.approve_agents(permit["id"], IDENTITY, critic="a", repair="a")
        ordinary, special = (self.factory.enqueue(r["id"]) for r in (approval, permit))
        self.assertEqual(self.factory.jobs.version(ordinary), PLANNED_VERSION)
        team = Team(Double(), Double())
        for job, given in ((ordinary, team), (special, None)):
            with self.assertRaises(ValueError):
                self.factory.work(job, given)
            self.assertEqual(self.factory.jobs.status(job)["state"], "APPROVED")
        # Each kind of worker refuses the other kind of approval.
        for record, version in ((approval, AGENT_VERSION), (permit, PLANNED_VERSION)):
            job = self.factory.jobs.enqueue(spec, record, version=version)
            status = self.factory.work(job, team if version == AGENT_VERSION else None)
            self.assertEqual((status["state"], status["outputs"]), ("BLOCKED", {}))
        with self.factory.store.connect() as db:
            db.execute("DELETE FROM approval_contracts WHERE approval_id=?", (approval["id"],))
        self.assertFalse(self.factory.authority.verify_agents(spec, permit))

    def test_only_free_agents_on_supported_print_maps(self):
        class Paid(Double):
            cost_usd = .01

        class Undeclared:
            name = "double:v1"
        for model in (Paid(), Undeclared()):
            with self.assertRaisesRegex(ValueError, "cost nothing"):
                Team(Double(), model)
        streams = dict(stream_review=True, geography=dict(source="copper-vale"), needs=["paper", "water", "large_type"])
        for options in (dict(medium=1), streams):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "Agents only work"):
                grant(self.factory, approve(self.factory, **options))

    def test_command_line(self):
        def run(*args):
            with (patch.object(cli, "Factory", return_value=self.factory), patch("builtins.print") as out,
                  patch("sys.argv", ["chart-chandler", *args])):
                code = cli.main()
            return code, out.call_args.args[0]
        approval = approve(self.factory)
        _, text = run("approve-agents", approval["id"], "--critic-model", "double:v1", "--repair-model", "double:v1",
                      "--reviewer", IDENTITY)
        job = json.loads(run("enqueue", json.loads(text)["id"])[1])["id"]
        self.assertEqual(run("work", job)[0], 2)
        self.assertEqual(run("work", job, "--answers", str(self.base / "missing"))[0], 2)
        self.assertEqual(self.factory.jobs.status(job)["state"], "APPROVED")
        (self.base / "answers").mkdir()
        self.assertEqual(run("work", job, "--answers", str(self.base / "answers"))[0], 1)
        self.assertEqual(self.last(job), ("BLOCKED", "MissingAnswer"))


class AgentCrashTests(TestCase):
    def child(self, root, job, stop, *drawn):
        env = os.environ | dict(PYTHONPATH=os.pathsep.join([str(ROOT / "services/factory"), str(ROOT)]))
        result = subprocess.run([sys.executable, "-W", "ignore", "-m", "tests.runner.test_agent_jobs", "--kill",
                                 str(root), job, str(stop), *map(str, drawn)], env=env, cwd=ROOT, capture_output=True, text=True)
        self.assertIn(result.returncode, (0, 42), result.stderr)
        expire(root)
        return result.returncode == 42

    def result(self, root, job):
        """Every checkpoint of a finished job, with its files rechecked against the ledger."""
        jobs = Runner(root)
        with jobs.snapshot() as db:
            row = jobs._row(db, job)
            done, charges = json.loads(row["done"]), json.loads(row["repairs"])
            self.assertEqual((row["state"], row["pending"], row["lease"]), ("BLOCKED", None, None))
            limits = json.loads((root / job / "spec.json").read_bytes())["limits"]
            _trace(db, job, done, limits, charges, AGENT_VERSION)
        for item in done.values():
            jobs._validate(root / job / "attempts" / item["key"], item["key"], item)
        return done

    def test_a_kill_at_every_agent_step_asks_nothing_twice(self):
        base = Path(self.enterContext(TemporaryDirectory())).resolve()
        start = base / "start"
        factory = factory_at(start)
        job = factory.enqueue(grant(factory, approve(factory))["id"])
        self.assertTrue(self.child(start, job, 0))
        self.assertFalse((start / "calls").exists())
        whole = shutil.copytree(start, base / "whole")
        self.assertFalse(self.child(whole, job, -1))
        expected = self.result(whole, job)
        self.assertEqual(human_review.status(factory_at(whole), job)["state"], "AWAITING_REVIEW")
        questions = sorted((whole / "calls").read_text().splitlines())
        self.assertEqual(len(questions), 5)
        steps = 0
        for stop in range(1, 100):
            root = shutil.copytree(start, base / str(stop))
            if not self.child(root, job, stop, whole):
                break
            steps = stop
            with self.subTest(stop=stop):
                kill(root, job, -1, whole)
                self.assertEqual(self.result(root, job), expected)
                self.assertEqual(sorted((root / "calls").read_text().splitlines()), questions)
            if stop % 10:
                shutil.rmtree(root)
            else:
                self.assertEqual(human_review.status(factory_at(root), job)["state"], "AWAITING_REVIEW")
        # Two agent stages in two attempts, five answers and one repair.
        self.assertGreaterEqual(steps, 30)
        self.assertLess(steps, 99)


if __name__ == "__main__" and sys.argv[1:2] == ["--kill"]:
    kill(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), *map(Path, sys.argv[5:]))
