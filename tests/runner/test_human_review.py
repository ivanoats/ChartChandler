"""Use synthetic decisions only in private copies of the native review trial."""
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from concurrent.futures import ThreadPoolExecutor
import io
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from chart_chandler import cli, human_review as review
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.intake import propose
from chart_chandler.workflow import Factory

TRIAL = os.getenv("CHART_REVIEW_TRIAL_RUNS")
FIXTURE = "Simulated reviewer for rollback tests"


def proposal(budget=3):
    answers = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
    return propose(dict(answers, page_budget=budget))


def _crash(root, job, before, receipt):
    factory = Factory(root / "runs")
    owner, name = (factory.store, "connect") if receipt else (factory.jobs, "_transaction")
    original = getattr(owner, name)

    @contextmanager
    def interrupted():
        with original() as db:
            yield db
            dirty = db.total_changes
            if dirty and before:
                os._exit(42)
        if dirty:
            os._exit(43)

    with patch.object(owner, name, interrupted), patch.object(review, "_identity", return_value=FIXTURE):
        if receipt:
            review.revise(factory, job, proposal(), receipt_sha256=receipt, response="Use three sheets")
        else:
            review.record(factory, job, root / "packet", root / "decision.json", confirm_owner_review=True)


class DraftRecovery(unittest.TestCase):
    def test_link_and_draft_share_one_transaction(self):
        factory = Factory(Path(self.enterContext(tempfile.TemporaryDirectory())))
        spec = review.drafts(proposal())[0]
        link = dict(parent_job="example", receipt_sha256="a"*64, request="More detail",
                    response="Use three sheets", spec_sha256=digest(spec))
        with factory.store.connect() as db:
            db.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON revision_links
                       BEGIN SELECT RAISE(ABORT, 'simulated interruption'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            factory.store.create(spec, revision=link)
        self.assertEqual(factory.store.list(), [])
        self.assertIsNone(factory.store.successor("example"))


@unittest.skipUnless(TRIAL, "Set CHART_REVIEW_TRIAL_RUNS to a fresh scripts/review_trials.py directory")
class OwnerReview(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.jobs = json.loads((Path(TRIAL) / "jobs.json").read_bytes())
        self.job = self.jobs["web"]["clean"]
        self.repeat = self.jobs["web"]["recovered"]
        self.runs = self.root / "runs"
        shutil.copytree(Path(TRIAL) / "runs", self.runs)
        self.factory = Factory(self.runs)
        self.packet = self.root / "packet"
        self.file = self.root / "decision.json"
        self.enterContext(patch.object(review, "_identity", return_value=FIXTURE))

    def prepare(self, decision, paired=False):
        packet = review.prepare(self.factory, self.job, self.packet, repeat=self.repeat if paired else None)
        self.assertEqual(packet["can_approve"], paired)
        form = review.read_json(self.packet / "template.json")
        form.update(decision=decision, reason="Synthetic reader task",
                    revision="Allow one more sheet for detail" if decision == "repair" else "")
        form["dimensions"] = {key: "Synthetic observation on sheet one" for key in form["dimensions"]}
        save(self.file, form)
        return form

    def record(self, **kwargs):
        return review.record(self.factory, self.job, self.packet, self.file,
                             confirm_owner_review=kwargs.get("confirm", True))

    def crash(self, before, receipt=None):
        child = multiprocessing.get_context("spawn").Process(target=_crash,
                   args=(self.root, self.job, before, receipt))
        child.start()
        child.join(60)
        self.assertEqual(child.exitcode, 42 if before else 43)
        self.factory = Factory(self.runs)
        return review.status(self.factory, self.job)

    def test_approve_survives_both_sides_of_commit_and_checks_live_repeat(self):
        self.job = self.jobs["print"]["clean"]
        self.repeat = self.jobs["print"]["recovered"]
        form = self.prepare("approve", paired=True)
        events = self.factory.jobs.events(self.job)
        self.assertEqual(self.crash(True)["state"], "AWAITING_REVIEW")
        saved = self.crash(False)
        self.assertEqual(saved["state"], "REVIEW_APPROVED")
        self.assertEqual(self.record(), saved)
        self.assertEqual(saved["receipt"]["form"], form)
        self.assertEqual(saved["receipt_sha256"], digest(saved["receipt"]))
        self.assertEqual(self.factory.jobs.events(self.job), events)
        self.assertEqual(self.factory.jobs.status(self.job)["state"], "BLOCKED")
        self.assertEqual(review.status(self.factory, self.repeat)["state"], "AWAITING_REVIEW")
        self.assertTrue(all(c["verdict"] == "pass" for c in saved["receipt"]["qa"]["checks"]))
        save(self.file, dict(form, decision="reject"))
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.record()
        other = self.factory.jobs.status(self.repeat)
        artifact = self.runs / other["outputs"]["render"] / "atlas.pdf"
        artifact.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            review.status(self.factory, self.job)

    def test_interrupted_request_survives_competing_decisions(self):
        form = self.prepare("repair")
        self.assertEqual(self.crash(True)["state"], "AWAITING_REVIEW")
        committed = self.crash(False)
        self.assertEqual(committed["state"], "REVISION_REQUESTED")
        self.assertEqual(committed["receipt"]["form"], form)
        self.assertIsNone(committed["successor"])
        other = self.root / "conflict.json"
        save(other, dict(form, decision="reject", revision=""))
        start = Barrier(2, timeout=10)

        def submit(path):
            start.wait()
            return review.record(self.factory, self.job, self.packet, path, confirm_owner_review=True)

        with ThreadPoolExecutor(2) as pool:
            retry = pool.submit(submit, self.file)
            conflict = pool.submit(submit, other)
            self.assertEqual(retry.result()["receipt_sha256"], committed["receipt_sha256"])
            with self.assertRaisesRegex(ValueError, "already recorded"):
                conflict.result()
        self.assertEqual(review.status(self.factory, self.job), committed)

    def test_authority_withdrawn_during_confirmation_cannot_commit(self):
        self.prepare("approve", paired=True)
        assess = review.adjudicate

        def revoke(current, repeat, *args, **kwargs):
            decision = assess(current, repeat, *args, **kwargs)
            with self.factory.store.connect() as db:
                db.execute("UPDATE drafts SET spec_sha256=? WHERE id=?",
                           ("f"*64, current["approval"]["draft_id"]))
            return decision

        with patch.object(review, "adjudicate", revoke), self.assertRaises(ValueError):
            self.record()
        with self.factory.jobs._transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM owner_reviews").fetchone()[0], 0)

    def test_repeat_changed_after_assessment_rolls_back_confirmation(self):
        self.prepare("approve", paired=True)
        assess = review.adjudicate

        def change_repeat(current, repeat, *args, **kwargs):
            decision = assess(current, repeat, *args, **kwargs)
            (repeat["inputs"]["render"] / "index.html").write_text("changed after assessment")
            return decision

        with patch.object(review, "adjudicate", change_repeat), self.assertRaisesRegex(ValueError, "artifact"):
            self.record()
        with self.factory.jobs._transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM owner_reviews").fetchone()[0], 0)

    def test_workers_can_write_while_a_review_is_assessed(self):
        self.prepare("approve", paired=True)
        assess = review.adjudicate
        writes = []

        def write(current, repeat, *args, **kwargs):
            with sqlite3.connect(self.runs / "jobs.sqlite3", timeout=0) as db:
                db.execute("INSERT INTO events(job, state, detail, at) VALUES('other', 'APPROVED', 'queued', 0)")
            db.close()
            writes.append(1)
            return assess(current, repeat, *args, **kwargs)

        with patch.object(review, "adjudicate", write):
            self.assertEqual(self.record()["state"], "REVIEW_APPROVED")
        self.assertEqual(writes, [1])

    def test_job_changed_during_assessment_cannot_commit(self):
        self.prepare("approve", paired=True)
        assess = review.adjudicate
        for table, statement in (("jobs", "UPDATE jobs SET state='CANCELLED' WHERE id=?"),
                                 ("events", "DELETE FROM events WHERE job=? AND detail='queued'")):
            def change(current, repeat, *args, **kwargs):
                decision = assess(current, repeat, *args, **kwargs)
                with self.factory.jobs._transaction() as db:
                    db.execute(statement, (self.repeat,))
                return decision

            with self.subTest(table=table), patch.object(review, "adjudicate", change), \
                    self.assertRaises(ValueError):
                self.record()
            with self.factory.jobs._transaction() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM owner_reviews").fetchone()[0], 0)
                db.execute("DELETE FROM events")
                db.execute("DELETE FROM jobs")
                with sqlite3.connect(Path(TRIAL) / "runs/jobs.sqlite3") as source:
                    for name in ("jobs", "events"):
                        for row in source.execute(f"SELECT * FROM {name}").fetchall():
                            db.execute(f"INSERT INTO {name} VALUES({','.join('?' * len(row))})", row)
                source.close()

    def test_decision_recorded_during_assessment_wins(self):
        form = self.prepare("reject")
        assess = review.adjudicate
        for decision in ("reject", "repair"):
            other = self.root / f"{decision}.json"
            save(other, dict(form, decision=decision, revision="More detail" if decision == "repair" else ""))
        nested = []

        def compete(*args, **kwargs):
            if not nested:
                nested.append(1)
                nested.append(review.record(self.factory, self.job, self.packet, self.root / "reject.json",
                                            confirm_owner_review=True))
            return assess(*args, **kwargs)

        with patch.object(review, "adjudicate", compete), self.assertRaisesRegex(ValueError, "already recorded"):
            review.record(self.factory, self.job, self.packet, self.root / "repair.json", confirm_owner_review=True)
        self.assertEqual(self.record(), nested[1])

    def test_revision_survives_both_sides_of_commit(self):
        self.prepare("repair")
        parent = self.record()
        receipt = parent["receipt_sha256"]
        self.assertEqual(parent["state"], "REVISION_REQUESTED")
        def revise(budget, pin=receipt):
            return review.revise(self.factory, self.job, proposal(budget),
                                 receipt_sha256=pin, response="Use three sheets")

        with self.assertRaisesRegex(ValueError, "changed draft"):
            revise(2)
        with self.assertRaisesRegex(ValueError, "receipt"):
            revise(3, "0"*64)
        count = len(self.factory.store.list())
        self.assertIsNone(self.crash(True, receipt)["successor"])
        self.assertEqual(len(self.factory.store.list()), count)
        saved = self.crash(False, receipt)["successor"]
        draft = revise(3)
        self.assertEqual(saved["draft_id"], draft["id"])
        self.assertEqual(self.factory.store.revision(draft["id"]), saved)
        self.assertEqual(draft["state"], "NEEDS_APPROVAL")
        self.assertEqual(len(self.factory.store.list()), count + 1)
        with self.assertRaisesRegex(ValueError, "different revision"):
            revise(1)
        approval = self.factory.authority.approve(draft["id"], draft["spec_sha256"], "TEST DOUBLE")
        job = self.factory.enqueue(approval["id"])
        self.assertEqual(self.factory.work(job)["state"], "BLOCKED")
        fresh = self.root / "fresh"
        self.assertEqual(review.prepare(self.factory, job, fresh)["revision"], saved)
        self.assertEqual(review.status(self.factory, job)["state"], "AWAITING_REVIEW")
        self.assertEqual(review.read_json(fresh / "template.json")["decision"], "")
        self.assertIn(saved["request"], (fresh / "review.html").read_text())
        with self.assertRaisesRegex(ValueError, "Stale"):
            review.record(self.factory, job, fresh, self.file, confirm_owner_review=True)

    def test_no_automatic_authority_or_export_substitution(self):
        form = self.prepare("approve")
        with self.assertRaisesRegex(ValueError, "confirm"):
            self.record(confirm=False)
        with self.assertRaisesRegex(ValueError, "repeat"):
            self.record()
        save(self.file, dict(form, decision="reject"))
        with self.assertRaisesRegex(ValueError, "Stale"):
            review.record(self.factory, self.repeat, self.packet, self.file, confirm_owner_review=True)
        path = self.packet / "artifacts/index.html"
        data = path.read_bytes()
        path.write_bytes(data + b" ")
        with self.assertRaisesRegex(ValueError, "packet differs"):
            self.record()
        path.write_bytes(data)
        self.assertEqual(self.record()["state"], "REJECTED")
        with self.factory.jobs._transaction() as db:
            db.execute("UPDATE owner_reviews SET sha256='bad'")
        with self.assertRaisesRegex(ValueError, "history"):
            review.status(self.factory, self.job)

    def test_cli_explicit_confirmation_and_receipt_lookup(self):
        def invoke(*args):
            with patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.root)), \
                    patch.object(sys, "argv", ["chart-chandler", *map(str, args)]), \
                    redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main(), 0)
                return json.loads(output.getvalue())

        self.prepare("repair")
        command = ("record-review", self.job, self.packet, self.file)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            invoke(*command, "--confirm")
        self.assertEqual(invoke("review-status", self.job)["state"], "AWAITING_REVIEW")
        receipt = invoke(*command, "--confirm-owner-review")
        self.assertEqual(receipt["receipt"]["review"]["reviewer"], FIXTURE)
        with self.assertRaisesRegex(ValueError, "review-status"):
            review.prepare(self.factory, self.job, self.root / "obsolete")
        save(self.file, proposal())
        draft = invoke("revision-draft", self.job, self.file, "--receipt-sha256", receipt["receipt_sha256"],
                       "--response", "Three sheets")
        result = invoke("review-status", self.job)
        self.assertEqual(result["successor"]["draft_id"], draft["id"])
        self.assertEqual(invoke("review", draft["id"])["revision"], result["successor"])

    def test_embedded_nul_cannot_publish_to_a_truncated_path(self):
        with self.assertRaises(ValueError):
            review.prepare(self.factory, self.job, self.root / "truncated\0suffix")
        self.assertFalse((self.root / "truncated").exists())

    def test_decision_cannot_commit_between_final_read_and_publication(self):
        publish = review._publish

        def compete(*args):
            db = sqlite3.connect(self.factory.jobs.path, timeout=0)
            try:
                db.execute("INSERT INTO owner_reviews VALUES(?,?,?,?)", (self.job, "test", b"", "test"))
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    db.commit()
            finally:
                db.close()
            publish(*args)

        with patch.object(review, "_publish", side_effect=compete):
            self.prepare("reject")
        self.assertTrue(self.packet.is_dir())

    def test_protect_other_jobs_and_recover_failed_export(self):
        alias = self.root / "alias"
        alias.symlink_to(self.runs / self.repeat / "attempts")
        with self.assertRaisesRegex(ValueError, "outside"):
            review.prepare(self.factory, self.job, alias / "illegal")
        self.assertFalse((alias / "illegal").exists())
        with patch.object(review, "_publish", side_effect=InterruptedError), self.assertRaises(InterruptedError):
            review.prepare(self.factory, self.job, self.packet)
        self.assertFalse(self.packet.exists())
        self.prepare("reject")
        with self.assertRaisesRegex(ValueError, "new export"):
            review.prepare(self.factory, self.job, self.packet)
