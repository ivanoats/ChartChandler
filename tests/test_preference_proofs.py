"""Synthetic preference controls without creating an approval or advancing a job."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import ROOT, digest, digest_bytes, save
from chart_chandler.workflow import Factory, stages
from scripts import preference_proofs as proofs


class PreferenceProofs(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        Factory(self.root)
        self.answers = json.loads((ROOT / "examples/agents/crossings.json").read_bytes())
        self.offer = proofs.build(proofs.propose(self.answers), proofs.Explorer)

    def test_extracts_and_remeasures_print_from_checked_inputs(self):
        option = self.offer["options"][0]
        spec = option["spec"]
        paths = {k: self.root / k for k in ("source", "design", "render", "evaluate", "candidate")}
        for path in paths.values():
            path.mkdir()
        callbacks = stages(dict(hash=digest(spec)))
        for key in ("source", "design", "render"):
            callbacks[key](spec, paths, paths[key])
        report = callbacks["evaluate"](spec, paths, paths["evaluate"])
        save(paths["evaluate"] / "evaluation.json", report)
        files = sorted(paths["render"].glob("page-*.png"))
        manifest = dict(artifacts=[dict(path=p.name, sha256=digest_bytes(p.read_bytes())) for p in files])
        save(paths["candidate"] / "candidate-manifest.json", manifest)
        proof = proofs._candidate(spec, paths)
        self.assertEqual(proof["candidate"], digest(manifest))
        self.assertEqual(proof["pages"], [p.read_bytes() for p in files])
        self.assertEqual(proof["metrics"]["labels"], 11)
        self.assertGreater(proof["metrics"]["stream_hits"], 0)
        with self.assertRaisesRegex(ValueError, "QA verdicts"):
            proofs._candidate(spec, paths, repaired_from=True)
        manifest["artifacts"][0]["sha256"] = "0" * 64
        save(paths["candidate"] / "candidate-manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "Changed proof page"):
            proofs._candidate(spec, paths)

    def test_pairing_preserves_edition_and_uses_only_repaired_jobs(self):
        ordinary = {"classic": (None, "a"), "field": ("b0", "b")}
        joint = {"field": (None, "c"), "classic": (None, "d"), "transit": (None, "e")}
        self.assertEqual(proofs._matches("design", {}, joint), [("c", "d"), ("c", "e")])
        self.assertEqual(proofs._matches("repair", ordinary, {}), [("b0", "b")])
        with self.assertRaisesRegex(ValueError, "Different clearance"):
            proofs._matches("clearance", ordinary, joint)
        del joint["transit"]
        self.assertEqual(proofs._matches("clearance", ordinary, joint), [("a", "d"), ("b", "c")])

    def test_rejects_foreign_design_or_missing_job_without_touching_ledgers(self):
        folder = self.root / "crossings-ordinary"
        folder.mkdir()
        path = folder / "designs.json"
        before = {p: p.read_bytes() for p in self.root.glob("*.sqlite3")}
        save(path, dict(self.offer, options=self.offer["options"][::-1]))
        with self.assertRaisesRegex(ValueError, "Unexpected design"):
            proofs.pairs(self.root, "repair")
        save(path, self.offer)
        with self.assertRaisesRegex(ValueError, "one planned job"):
            proofs.pairs(self.root, "repair")
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.glob("*.sqlite3")})

    def test_proof_requires_verification_then_measures_first_and_last(self):
        job = "a" * 32
        option = self.offer["options"][1]
        done = {k + "-0": dict(key=digest(k)) for k in ("candidate", "render", "evaluate")}
        (self.root / job / "attempts").mkdir(parents=True)
        with closing(sqlite3.connect(self.root / "jobs.sqlite3")) as db:
            db.execute("INSERT INTO jobs(id,state,spec_hash,approval_hash,version,done) VALUES(?,?,?,?,?,?)",
                       (job, "BLOCKED", option["spec_sha256"], "b" * 64, proofs.PLANNED_VERSION, json.dumps(done)))
            db.commit()
        with TemporaryDirectory() as folder:
            factory = proofs._snapshot(self.root, Path(folder))
            with factory.jobs.snapshot() as db, self.assertRaises(ValueError):
                proofs._proof(self.root, factory, db, option, "ordinary", "repair")
        with TemporaryDirectory() as folder:
            factory = proofs._snapshot(self.root, Path(folder))
            inputs = dict(render=Path("final"), source=Path("shared"))
            checked = dict(inputs=inputs, spec=option["spec"], approval=dict(reviewer=proofs.TEST_IDENTITY))
            with (
                factory.jobs.snapshot() as db,
                patch.object(proofs, "verified", return_value=checked),
                patch.object(proofs, "_candidate", side_effect=["last", "first"]) as measure,
            ):
                result = proofs._proof(self.root, factory, db, option, "ordinary", "repair")
            self.assertEqual(result, ("first", "last"))
            final, first = measure.call_args_list
            self.assertEqual(final.args[1], inputs)
            base = factory.jobs.runs / job / "attempts"
            self.assertEqual(first.args[1]["render"], base / digest("render") / "artifacts")
            self.assertEqual(first.args[1]["source"], inputs["source"])
            self.assertTrue(first.kwargs["repaired_from"])

    def test_rejects_links_and_live_registry(self):
        outside = self.root / "jobs.sqlite3"
        source = self.root / "proof"
        source.mkdir()
        (source / "attempts").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "single local proof"):
            proofs._copy_job(source, self.root / "target")
        (self.root / "jobs.sqlite3-wal").touch()
        with self.assertRaisesRegex(ValueError, "Close the proof registry"):
            proofs.pairs(self.root, "design")
