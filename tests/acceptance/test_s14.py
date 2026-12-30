"""Independent S14 checks on private copies of scripts/review_trials.py controls."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from chart_chandler import human_review
from chart_chandler.contracts import canonical, digest
from chart_chandler.workflow import Factory


TRIAL = os.getenv("CHART_REVIEW_TRIAL_RUNS")
SHARED = ["source", "design", "selection"]
ATTEMPT = ["render", "candidate", "evaluate", "evidence"]
STAGES = SHARED + [name + "-0" for name in ATTEMPT] + ATTEMPT
STATES = ["SOURCING", "DESIGNING", "SELECTING"]
CHECKS = ["RENDERING", "RECORDING", "EVALUATING", "REVIEW_PENDING"]


def checksums(folder):
    return {f.relative_to(folder).as_posix(): sha256(f.read_bytes()).hexdigest()
            for f in folder.rglob("*") if f.is_file()}


@skipUnless(TRIAL, "Needs a fresh scripts/review_trials.py control directory")
class RecoveredEvidence(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = json.loads((Path(TRIAL) / "jobs.json").read_bytes())
        self.runs = self.root / "runs"
        shutil.copytree(Path(TRIAL) / "runs", self.runs)
        self.factory = Factory(self.runs)
        self.db = self.enterContext(closing(sqlite3.connect(self.runs / "jobs.sqlite3", isolation_level=None)))
        self.db.row_factory = sqlite3.Row
        self.assertEqual(self.db.execute("SELECT count(*) FROM owner_reviews").fetchone()[0], 0)
        self.job = self.jobs["web"]["recovered"]
        self.enterContext(patch.object(human_review, "_identity", return_value="A6 synthetic fixture"))
        # Local review and authority checks must not launch programs or resolve remote inputs.
        for target in ("socket.socket.connect", "socket.getaddrinfo", "subprocess.Popen"):
            guard = self.enterContext(patch(target, side_effect=AssertionError(target)))
            self.addCleanup(guard.assert_not_called)

    def trace(self, job, recovered):
        events = [dict(row) for row in self.db.execute("SELECT * FROM events WHERE job=? ORDER BY id", (job,))]
        expected = [("APPROVED", "queued")]
        for i, state in enumerate(STATES + CHECKS + CHECKS):
            expected.append((state, "start"))
            if recovered and i == len(STATES):
                expected.append((state, "recover"))
            expected.append((state, "checkpoint"))
            if i == len(STATES) + len(CHECKS) - 1:
                expected.append(("REPAIRING", "repair"))
        expected.append(("BLOCKED", "independent checks incomplete or failed"))
        self.assertEqual([(row["state"], row["detail"]) for row in events], expected)
        return digest(events)

    def inspect(self, job, medium):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        self.assertEqual(row["state"], "BLOCKED")
        self.assertTrue(all(row[k] is None for k in ("lease", "expires", "pending")))
        self.assertEqual(json.loads(row["repairs"]), {"render": 1})
        base = self.runs / job
        spec, approval = [json.loads((base / name).read_bytes()) for name in ("spec.json", "approval.json")]
        self.assertEqual((row["spec_hash"], row["approval_hash"]), (digest(spec), digest(approval)))
        self.assertEqual(approval["spec_sha256"], digest(spec))
        self.assertEqual((spec["limits"]["max_cost_usd"], approval["max_cost_usd"]), (0, 0))
        self.assertEqual(spec["sources"][0]["uri"], "fixtures/juniper-wash.geojson")
        done = json.loads(row["done"])
        self.assertEqual(list(done), STAGES)
        attempts = base / "attempts"
        self.assertEqual(sorted(p.name for p in attempts.iterdir()), sorted(v["key"] for v in done.values()))
        files = {}
        for name, entry in done.items():
            path = attempts / entry["key"]
            manifest = json.loads((path / "manifest.json").read_bytes())
            self.assertEqual(digest(manifest), entry["manifest"])
            self.assertEqual(manifest["key"], entry["key"])
            self.assertEqual(manifest["stage"], name.split("-")[0])
            self.assertEqual(manifest["spec_sha256"], digest(spec))
            files[name] = path / "artifacts"
            self.assertEqual(manifest["files"], checksums(files[name]))
        products = []
        for suffix in ("-0", ""):
            candidate = json.loads((files["candidate" + suffix] / "candidate-manifest.json").read_bytes())
            report = json.loads((files["evidence" + suffix] / "qa-report.json").read_bytes())
            artifacts = checksums(files["render" + suffix])
            self.assertEqual({a["path"]: a["sha256"] for a in candidate["artifacts"]}, artifacts)
            self.assertEqual(candidate["run_id"], job)
            self.assertEqual(candidate["attempt_id"], done["render" + suffix]["key"])
            self.assertEqual(candidate["medium"], medium)
            self.assertEqual(report["candidate_hash"], digest(candidate))
            verdicts = {c["id"]: c["verdict"] for c in report["checks"]}
            self.assertEqual(set(verdicts), set(spec["acceptance_checks"]))
            self.assertEqual({key for key, value in verdicts.items() if value == "unverified"}, {"VIS-01", "RUN-01"})
            self.assertEqual({key for key, value in verdicts.items() if value == "fail"}, {"LBL-01"} if suffix else set())
            products.append({k: v for k, v in artifacts.items() if k != "run.json"})
        self.assertNotEqual(*products)
        return products, dict(job_id=job, medium=medium, spec_sha256=digest(spec), approval_sha256=digest(approval),
                              attempt_id=candidate["attempt_id"], candidate_sha256=digest(candidate),
                              qa_sha256=digest(report), artifacts=artifacts)

    def approve_copy(self, medium):
        pair = self.jobs[medium]
        recovered, clean = pair["recovered"], pair["clean"]
        before = {job: checksums(self.runs / job) for job in pair.values()}
        first, binding = self.inspect(recovered, medium)
        second, repeat = self.inspect(clean, medium)
        self.assertEqual(first, second)
        packet = self.root / medium
        human_review.prepare(self.factory, recovered, packet, repeat=clean)
        form = json.loads((packet / "template.json").read_bytes())
        self.assertEqual((form["binding"], form["repeat"]), (binding, repeat))
        form.update(decision="approve", reason="Simulation in a temporary copy",
                    dimensions={key: "Synthetic observation for " + key for key in form["dimensions"]})
        answers = self.root / "fixture.json"
        answers.write_bytes(canonical(form))
        result = human_review.record(self.factory, recovered, packet, answers, confirm_owner_review=True)
        self.assertEqual(result["state"], "REVIEW_APPROVED")
        receipt = result["receipt"]
        self.assertEqual(receipt["form"], form)
        self.assertEqual(result["receipt_sha256"], digest(receipt))
        self.assertEqual(receipt["events_sha256"], self.trace(recovered, True))
        self.assertEqual(receipt["repeat_events_sha256"], self.trace(clean, False))
        self.assertEqual(receipt["review"]["candidate_hash"], binding["candidate_sha256"])
        self.assertEqual(receipt["review"]["qa_hash"], digest(receipt["qa"]))
        self.assertEqual(receipt["qa"]["candidate_hash"], binding["candidate_sha256"])
        self.assertEqual(receipt["review"]["reviewer"], "A6 synthetic fixture")
        self.assertTrue(all(row["verdict"] == "pass" for row in receipt["qa"]["checks"]))
        restarted = Factory(self.runs)
        self.assertEqual(human_review.status(restarted, recovered), result)
        self.assertEqual({job: checksums(self.runs / job) for job in pair.values()}, before)
        self.assertEqual(restarted.jobs.status(recovered)["state"], "BLOCKED")
        return receipt

    def test_recovered_pair_hashes_and_exact_confirmation(self):
        for medium in ("print", "web"):
            with self.subTest(medium=medium):
                self.approve_copy(medium)
        recorded = {row[0] for row in self.db.execute("SELECT job FROM owner_reviews")}
        self.assertEqual(recorded, {pair["recovered"] for pair in self.jobs.values()})

    def test_refuse_rehashed_cross_job_report(self):
        def last(job):
            done = json.loads(self.db.execute("SELECT done FROM jobs WHERE id=?", (job,)).fetchone()[0])
            return done, self.runs / job / "attempts" / done["evidence"]["key"]

        done, path = last(self.job)
        _, other = last(self.jobs["web"]["clean"])
        qa = Path("artifacts/qa-report.json")
        shutil.copyfile(other / qa, path / qa)
        manifest = json.loads((path / "manifest.json").read_bytes())
        manifest["files"] = checksums(path / "artifacts")
        (path / "manifest.json").write_bytes(canonical(manifest))
        done["evidence"]["manifest"] = digest(manifest)
        self.db.execute("UPDATE jobs SET done=? WHERE id=?", (json.dumps(done), self.job))
        with self.assertRaises(ValueError):
            human_review.status(self.factory, self.job)

    def test_receipt_replays_against_original_trace_and_observations(self):
        receipt = self.approve_copy("web")
        clean = self.jobs["web"]["clean"]
        # Keep event order, stages and all delivered bytes intact.
        self.db.execute("UPDATE events SET at=at+1 WHERE job=? AND state='APPROVED'", (clean,))
        with self.assertRaises(ValueError):
            human_review.status(self.factory, self.job)
        self.db.execute("UPDATE events SET at=at-1 WHERE job=? AND state='APPROVED'", (clean,))
        receipt["qa"]["checks"][0]["observed"] = "Altered observation"
        updated = digest(receipt["qa"])
        receipt["review"]["qa_hash"] = updated
        for ref in receipt["review"]["upstream"]:
            if ref["type"] == "qa-report":
                ref["sha256"] = updated
        self.db.execute("UPDATE owner_reviews SET payload=?, sha256=? WHERE job=?",
                        (canonical(receipt), digest(receipt), self.job))
        with self.assertRaises(ValueError):
            human_review.status(self.factory, self.job)

    def test_stale_draft_registry_pin_blocks_review_and_requeue(self):
        approval = json.loads((self.runs / self.job / "approval.json").read_bytes())
        with self.factory.store.connect() as db:
            db.execute("UPDATE drafts SET spec_sha256=? WHERE id=?", ("f" * 64, approval["draft_id"]))
        with self.assertRaises(ValueError):
            human_review.status(self.factory, self.job)
        with self.assertRaises(ValueError):
            self.factory.enqueue(approval["id"])

    def test_relinked_remote_source_or_paid_authority_cannot_open_a_new_job(self):
        before = self.factory.jobs.recent()
        base = self.runs / self.job
        for fault in ("network", "limit", "approval"):
            spec, approval = [json.loads((base / name).read_bytes()) for name in ("spec.json", "approval.json")]
            if fault == "network":
                spec["sources"][0]["uri"] = "https://invalid.example/snapshot.geojson"
            elif fault == "limit":
                spec["limits"]["max_cost_usd"] = 1
            else:
                approval["max_cost_usd"] = 1
            approval["spec_sha256"] = digest(spec)
            with self.factory.store.connect() as db:
                db.execute("UPDATE drafts SET spec_json=?, spec_sha256=? WHERE id=?",
                           (canonical(spec).decode(), digest(spec), approval["draft_id"]))
                db.execute("UPDATE approvals SET record=? WHERE id=?", (canonical(approval), approval["id"]))
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                self.factory.enqueue(approval["id"])
        self.assertEqual(self.factory.jobs.recent(), before)
