"""Fence independent planned dispatchers at claim, intent and checkpoint boundaries."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import ROOT, canonical, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.runner import Blocked, Busy, PENDING_STAGES, PLANNED_VERSION, Runner
from chart_chandler.workflow import Factory


class Interrupt(BaseException):
    pass


class PlannedRaces(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.worker = Runner(self.root, lease_seconds=600)
        self.other = Runner(self.root)
        self.spec = dict(synthetic=True, acceptance_checks=["LBL-01"], limits=dict(
            max_cost_usd=0, max_runtime_seconds=120, max_repairs_per_stage=2, max_repairs_total=5))
        self.approval = dict(max_cost_usd=0, test_double=True)
        self.calls = []
        self.revoked = Event()

    def enqueue(self):
        return self.worker.enqueue(self.spec, self.approval, version=PLANNED_VERSION)

    def work(self, worker, job, hold=None):
        def adapter(stage):
            def run(spec, inputs, output):
                self.calls.append(stage)
                if hold and stage == "render":
                    hold()
                if stage == "evaluate":
                    return dict(version="0.1", accepted=False, checks=[])
                (output / stage).write_text("old" if hold else "new")
            return run

        return worker.run(job, {name: adapter(name) for name in PENDING_STAGES},
                          verify=lambda s, a: a == self.approval and not self.revoked.is_set(),
                          verify_evidence=lambda s, inputs: list(inputs) == list(PENDING_STAGES),
                          version=PLANNED_VERSION, repair=lambda *_: None)

    def expire(self, job):
        # Deterministic lease expiry without assuming a scheduler delay.
        with self.other._transaction() as db:
            db.execute("UPDATE jobs SET expires=0 WHERE id=?", (job,))

    def checkpoints(self, job):
        return [e["state"] for e in self.other.events(job) if e["detail"] == "checkpoint"]

    def test_simultaneous_claims_run_one_copy(self):
        job = self.enqueue()
        ready, lost = Barrier(2, timeout=10), Event()

        def claim(worker):
            ready.wait()
            try:
                return self.work(worker, job, lambda: lost.wait(10))["state"]
            except Busy:
                lost.set()
                return "busy"

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(claim, (self.worker, self.other)), ["BLOCKED", "busy"])
        self.assertEqual(self.calls, list(PENDING_STAGES))
        self.assertEqual(self.checkpoints(job), list(PENDING_STAGES.values()))

    def test_replacement_completes_while_stale_callback_cannot_commit(self):
        job = self.enqueue()
        entered, release = Event(), Event()

        def hold():
            entered.set()
            release.wait(10)

        with ThreadPoolExecutor(1) as pool:
            stale = pool.submit(self.work, self.worker, job, hold)
            try:
                self.assertTrue(entered.wait(10))
                self.expire(job)
                final = self.work(self.other, job)
                events = self.other.events(job)
            finally:
                release.set()
            with self.assertRaises(Busy):
                stale.result(timeout=10)
        self.assertEqual(final["state"], "BLOCKED")
        self.assertEqual(final["repairs"], {"render": 1})
        self.assertEqual(self.calls, [*list(PENDING_STAGES)[:3], "render", *list(PENDING_STAGES)[3:]])
        self.assertEqual(self.checkpoints(job), list(PENDING_STAGES.values()))
        self.assertEqual(self.worker.events(job), events)
        self.assertEqual(self.worker.artifact(job, "render", "render"), b"new")

    def interrupt(self, job, after):
        rename = Path.rename

        def stop(path, target):
            if (path / "artifacts/render").exists():
                if after:
                    rename(path, target)
                raise Interrupt
            return rename(path, target)

        with patch.object(Path, "rename", stop), self.assertRaises(Interrupt):
            self.work(self.worker, job)
        with self.other._transaction() as db:
            pending = json.loads(db.execute("SELECT pending FROM jobs WHERE id=?", (job,)).fetchone()[0])
        path = (self.root / job / "attempts" / pending["key"] if after
                else self.root / job / "staging" / pending["temp"])
        self.assertEqual((path / "artifacts/render").read_text(), "new")

    def test_missing_or_misdirected_intent_never_reruns_a_moved_render(self):
        for fault in ("missing", "alias", "key"):
            with self.subTest(fault=fault):
                self.calls.clear()
                job = self.enqueue()
                self.interrupt(job, after=True)
                self.expire(job)
                with self.other._transaction() as db:
                    item = json.loads(self.other._row(db, job)["pending"])
                    if fault == "key":
                        item["key"] = "0" * 64
                    else:
                        item["temp"] = "./" + item["temp"]
                    db.execute("UPDATE jobs SET pending=? WHERE id=?",
                               (None if fault == "missing" else json.dumps(item), job))
                final = self.work(self.other, job)
                self.assertEqual(final["state"], "BLOCKED")
                self.assertEqual(list(final["outputs"]), list(PENDING_STAGES)[:3])
                self.assertEqual(self.calls, list(PENDING_STAGES)[:4])
                self.assertEqual(final["repairs"], {})

    def test_cancel_or_withdraw_on_either_side_of_pending_rename(self):
        for after in (False, True):
            for cancel in (True, False):
                with self.subTest(after=after, cancel=cancel):
                    self.calls.clear()
                    self.revoked.clear()
                    job = self.enqueue()
                    self.interrupt(job, after)
                    if cancel:
                        self.other.cancel(job)
                    else:
                        self.revoked.set()
                        self.expire(job)
                    final = self.work(self.other, job)
                    self.assertEqual(final["state"], "CANCELLED" if cancel else "BLOCKED")
                    self.assertEqual(self.work(self.worker, job), final)
                    self.assertEqual(self.calls, list(PENDING_STAGES)[:4])
                    self.assertEqual(list(final["outputs"]), list(PENDING_STAGES)[:3])
                    self.assertEqual(self.checkpoints(job), list(PENDING_STAGES.values())[:3])
                    with self.assertRaises(KeyError):
                        self.other.artifact(job, "render", "render")

    def test_withdrawal_or_timeout_during_rename_prevents_checkpoint(self):
        rename = Path.rename
        for revoke in (True, False):
            with self.subTest(revoke=revoke), patch("chart_chandler.runner.time.time", return_value=1000) as clock:
                self.calls.clear()
                self.revoked.clear()
                job = self.enqueue()

                def invalidate(path, target):
                    result = rename(path, target)
                    if (target / "artifacts/render").exists():
                        if revoke:
                            self.revoked.set()
                        else:
                            clock.return_value += 121
                    return result

                with patch.object(Path, "rename", invalidate):
                    result = self.work(self.worker, job)
                self.assertEqual(result["state"], "BLOCKED")
                self.assertEqual(self.calls, list(PENDING_STAGES)[:4])
                self.assertEqual(list(result["outputs"]), list(PENDING_STAGES)[:3])
                self.assertEqual(self.checkpoints(job), list(PENDING_STAGES.values())[:3])

    def test_lease_expires_after_rename_and_successor_adopts_the_moved_bytes(self):
        rename = Path.rename
        with patch("chart_chandler.runner.time.time", return_value=1000) as clock:
            job = self.enqueue()
            first = Runner(self.root, lease_seconds=30)

            def expire(path, target):
                result = rename(path, target)
                if (target / "artifacts/render").exists():
                    clock.return_value += 31
                return result

            with patch.object(Path, "rename", expire), self.assertRaises(Busy):
                self.work(first, job)
            self.assertNotIn("render", self.other.status(job)["outputs"])
            result = self.work(self.other, job)
            self.assertEqual(result["state"], "BLOCKED")
            self.assertEqual(result["repairs"], {})
            self.assertEqual(self.calls, list(PENDING_STAGES))
            self.assertEqual(self.checkpoints(job), list(PENDING_STAGES.values()))
            recovered = [e["state"] for e in self.other.events(job) if e["detail"] == "recover"]
            self.assertEqual(recovered, ["RENDERING"])

    def test_invalid_cost_never_creates_a_planned_job(self):
        for field in (self.approval, self.spec["limits"]):
            for cost in (False, None, "0", 0.01):
                with self.subTest(field=field, cost=cost), patch.dict(field, max_cost_usd=cost):
                    with self.assertRaises(Blocked):
                        self.enqueue()
        self.assertEqual(self.other.recent(), [])

    def test_relinked_remote_source_cannot_trigger_network_or_work(self):
        factory = Factory(self.root)
        answers = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
        spec = drafts(propose(answers))[0]
        draft = factory.store.create(spec)
        approval = factory.authority.approve(draft["id"], digest(spec), "TEST DOUBLE")
        job = factory.enqueue(approval["id"])
        spec["sources"][0]["uri"] = "https://unapproved.invalid/atlas.geojson"
        # Relink the stored draft, authority and job. The live local source
        # policy must still reject this job without resolving the URI.
        approval["spec_sha256"] = digest(spec)
        (self.root / job / "spec.json").write_bytes(canonical(spec))
        (self.root / job / "approval.json").write_bytes(canonical(approval))
        with factory.store.connect() as db:
            db.execute("UPDATE drafts SET spec_json=?, spec_sha256=? WHERE id=?",
                       (canonical(spec).decode(), digest(spec), draft["id"]))
            db.execute("UPDATE approvals SET record=? WHERE id=?", (canonical(approval), approval["id"]))
        with self.other._transaction() as db:
            db.execute("UPDATE jobs SET spec_hash=?, approval_hash=? WHERE id=?",
                       (digest(spec), digest(approval), job))
        with patch("socket.getaddrinfo") as dns, patch("socket.socket.connect") as connect, \
                patch("subprocess.Popen") as spawn:
            result = factory.work(job)
            dns.assert_not_called()
            connect.assert_not_called()
            spawn.assert_not_called()
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(result["outputs"], {})
        self.assertEqual([e["state"] for e in self.worker.events(job)], ["APPROVED", "BLOCKED"])
