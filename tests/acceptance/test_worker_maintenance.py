"""A6. Exercise the public worker boundary in disposable local registries."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from chart_chandler import evaluate, human_review
from chart_chandler.contracts import ROOT, canonical, digest
from chart_chandler.evaluate import guide
from chart_chandler.runner import Runner
from chart_chandler.store import DraftStore
from chart_chandler.workflow import Factory


class WorkerMaintenance(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.runs = self.root / "runs"
        self.spec = json.loads((ROOT / "examples/fictional-web.json").read_bytes())
        self.approval = dict(test_double=True, max_cost_usd=0)

    def test_failure_details_stay_private_even_with_chained_exceptions(self):
        worker = Runner(self.runs)
        job = worker.enqueue(self.spec, self.approval)
        marker = "private-" + uuid4().hex

        def source(spec, inputs, output):
            (output / "input").write_text("checkpoint")

        def fail(spec, inputs, output):
            try:
                raise ValueError(f"Bearer {marker}")
            except ValueError as cause:
                error = RuntimeError(f"{output}/{marker}")
                error.add_note(marker)
                raise error from cause

        status = worker.run(job, dict(source=source, design=fail), verify=lambda *_: True)
        self.assertEqual(status["state"], "FAILED")
        self.assertEqual(Runner(self.runs).status(job), status)
        failure = status["failure"]
        self.assertEqual(failure["stage"], "design")
        self.assertEqual(worker.events(job)[-1]["failure"], failure)
        self.assertTrue(failure["message"])
        path = self.runs / job / failure["diagnostic"]
        self.assertEqual(path.resolve().parent, self.runs / job)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertTrue(json.loads(path.read_bytes())["traceback"])
        public = json.dumps([status, worker.events(job), worker.recent()])
        self.assertNotIn("traceback", public)
        for secret in (str(self.root), marker, __file__):
            self.assertNotIn(secret, public + path.read_text())
        self.assertEqual(worker.artifact(job, "source", "input"), b"checkpoint")
        with self.assertRaises(KeyError):
            worker.artifact(job, "source", path.name)

    def test_missing_chromium_provides_setup_advice_without_local_path(self):
        (self.root / "index.html").touch()
        (self.root / "full.png").touch()
        missing = self.root / "private-missing-browser"
        for probe in (evaluate.browser, guide.browser):
            with self.subTest(probe=probe), patch.dict(os.environ, CHART_CHROMIUM=str(missing)):
                result = probe(self.root)
                self.assertEqual(result["verdict"], "unverified")
                self.assertEqual(result["scale"], "unverified")
                self.assertIn("CHART_CHROMIUM", result["observation"])
                self.assertNotIn(str(missing), json.dumps(result))
            with self.subTest(probe=probe), patch("subprocess.run", side_effect=FileNotFoundError(str(missing))):
                result = probe(self.root)
                self.assertEqual(result["verdict"], "unverified")
                self.assertIn("Node", result["observation"])
                self.assertNotIn(str(missing), json.dumps(result))

    def test_upgrade_keeps_live_draft_grant_and_checkpoint_resumable(self):
        factory = Factory(self.runs)
        draft = factory.store.create(dict(self.spec, status="draft"))
        grant = factory.authority.approve(draft["id"], draft["spec_sha256"], "Disposable migration fixture")
        job = factory.enqueue(grant["id"])
        version = factory.jobs.version(job)
        calls = []

        def source(spec, inputs, output):
            calls.append("source")
            (output / "first").write_bytes(b"keep")

        class Stop(BaseException):
            pass

        def interrupted(spec, inputs, output):
            raise Stop

        def resumed(spec, inputs, output):
            (output / "second").write_bytes((inputs["source"] / "first").read_bytes())

        with self.assertRaises(Stop):
            factory.jobs.run(job, dict(source=source, design=interrupted), version=version,
                             verify=factory.authority.verify)
        previous = factory.jobs.events(job)
        # Reproduce the v0 version flags from the previous release on a populated
        # job with a real grant, events, source manifest and an expired claim.
        for file in ("jobs.sqlite3", "drafts.sqlite3"):
            with closing(sqlite3.connect(self.runs / file, isolation_level=None)) as db:
                if file == "jobs.sqlite3":
                    db.execute("UPDATE jobs SET expires=0 WHERE id=?", (job,))
                db.execute("PRAGMA user_version=0")
        restarted = Factory(self.runs)
        self.assertEqual(restarted.jobs.events(job), previous)
        self.assertEqual(restarted.authority.load(grant["id"]), grant)
        self.assertEqual(restarted.store.get(draft["id"]), draft)
        stages = dict(source=source, design=resumed, render=resumed, evaluate=lambda *_: {})
        status = restarted.jobs.run(job, stages, version=version, verify=restarted.authority.verify)
        self.assertEqual(status["state"], "BLOCKED")
        self.assertEqual(set(status["outputs"]), set(stages))
        self.assertEqual(calls, ["source"])
        self.assertEqual(restarted.jobs.artifact(job, "render", "second"), b"keep")

    def test_worker_and_draft_store_reject_newer_versions_without_writes(self):
        factory = Factory(self.runs)
        factory.jobs.enqueue(self.spec, self.approval)
        for path, reopen in ((self.runs / "jobs.sqlite3", lambda: Runner(self.runs)),
                             (self.runs / "drafts.sqlite3", lambda: DraftStore(self.runs / "drafts.sqlite3"))):
            with self.subTest(file=path.name):
                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute("PRAGMA user_version = 999")
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    reopen()
                self.assertEqual(path.read_bytes(), before)

    def test_dry_run_excludes_links_evidence_registered_jobs_and_stray_receipts(self):
        from chart_chandler.runner.maintenance import prune
        worker = Runner(self.runs)
        active = worker.enqueue(self.spec, self.approval)
        orphan, sealed, reviewed, alias = [self.runs / uuid4().hex for _ in range(4)]
        for path in (orphan, sealed, reviewed):
            (path / "attempts").mkdir(parents=True)
        (sealed / "attempts" / "proof").write_bytes(b"preserve")
        alias.symlink_to(orphan, target_is_directory=True)
        with closing(sqlite3.connect(self.runs / "jobs.sqlite3", isolation_level=None)) as db:
            db.execute("INSERT INTO owner_reviews VALUES(?,?,?,?)", (reviewed.name, "test", b"test", "test"))
        before = (self.runs / "jobs.sqlite3").read_bytes()
        plan = prune(self.runs)
        self.assertEqual((self.runs / "jobs.sqlite3").read_bytes(), before)
        self.assertEqual([row["id"] for row in plan["orphans"]], [orphan.name])
        self.assertEqual(plan["removed"], [])
        self.assertTrue(orphan.is_dir())
        self.assertEqual(prune(self.runs, confirm=plan["pin"])["removed"], [orphan.name])
        self.assertFalse(orphan.exists())
        self.assertTrue(alias.is_symlink())
        self.assertTrue(reviewed.is_dir())
        self.assertEqual((sealed / "attempts" / "proof").read_bytes(), b"preserve")
        self.assertEqual(worker.status(active)["state"], "APPROVED")
        self.assertTrue((self.runs / active / "approval.json").is_file())

    def test_late_ledger_registration_invalidates_cleanup_consent(self):
        from chart_chandler.runner.maintenance import prune
        Runner(self.runs)
        orphan = self.runs / uuid4().hex
        (orphan / "attempts").mkdir(parents=True)
        plan = prune(self.runs)
        self.assertEqual([row["id"] for row in plan["orphans"]], [orphan.name])
        with closing(sqlite3.connect(self.runs / "jobs.sqlite3", isolation_level=None)) as db:
            db.execute("INSERT INTO events(job,state,detail,at) VALUES(?,?,?,?)",
                       (orphan.name, "APPROVED", "queued", 0))
        with self.assertRaises(ValueError):
            prune(self.runs, confirm=plan["pin"])
        self.assertTrue((orphan / "attempts").is_dir())

    def test_export_snapshot_permits_writes_and_respects_late_destination_or_receipt(self):
        factory = Factory(self.runs)
        job = factory.jobs.enqueue(self.spec, self.approval)
        binding = dict(job_id=job, candidate_sha256="a"*64, artifacts={})
        candidate = dict(binding=binding, approval=dict(draft_id="fake"), spec=self.spec)
        target = self.root / "packet"
        # Stub only the verified candidate inputs and document generator. Exercise
        # the real snapshot, live decision read and directory publication.
        self.enterContext(patch.object(human_review, "verified", return_value=candidate))
        self.enterContext(patch.object(human_review, "_packet", return_value=({"doc": b"sheet"}, False)))
        expected = human_review._expected

        def intervene(*args):
            with closing(sqlite3.connect(self.runs / "jobs.sqlite3", timeout=0, isolation_level=None)) as db:
                db.execute("INSERT INTO events(job,state) VALUES('other','APPROVED')")
                self.assertEqual(human_review.status(factory, job)["state"], "AWAITING_REVIEW")
                if not target.exists():
                    target.mkdir()
                else:
                    record = dict(form=dict(binding=binding))
                    db.execute("INSERT INTO owner_reviews VALUES(?,?,?,?)",
                               (job, binding["candidate_sha256"], canonical(record), digest(record)))
            return expected(*args)

        self.enterContext(patch.object(human_review, "_expected", side_effect=intervene))
        with self.assertRaises(FileExistsError):
            human_review.prepare(factory, job, target)
        self.assertEqual(list(target.iterdir()), [])
        other = self.root / "another"
        with self.assertRaisesRegex(ValueError, "decision"):
            human_review.prepare(factory, job, other)
        self.assertFalse(other.exists())
        self.assertEqual(list(self.root.glob(".review-*")), [])
