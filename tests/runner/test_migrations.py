"""Upgrade local files without replacing a checkpoint, draft or receipt."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import store

from chart_chandler.runner import Runner
from chart_chandler.store import DraftStore


def version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


class RegistryMigration(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = self.root / "jobs.sqlite3"
        self.drafts = self.root / "drafts.sqlite3"

    def test_rebuild_legacy_index_without_rewriting_jobs(self):
        # Freeze the core schema from b2d654e independently of the migrations.
        with closing(sqlite3.connect(self.jobs)) as db:
            db.executescript("""
                CREATE TABLE jobs (
                    id TEXT PRIMARY KEY, state TEXT NOT NULL, spec_hash TEXT NOT NULL,
                    approval_hash TEXT NOT NULL, version TEXT NOT NULL, deadline REAL,
                    lease TEXT, expires REAL, done TEXT DEFAULT '{}', pending TEXT,
                    repairs TEXT DEFAULT '{}');
                CREATE TABLE events (
                    id INTEGER PRIMARY KEY, job TEXT, state TEXT, detail TEXT, at REAL);
                CREATE TABLE owner_reviews (
                    job TEXT PRIMARY KEY REFERENCES jobs(id), candidate TEXT UNIQUE NOT NULL,
                    payload BLOB NOT NULL, sha256 TEXT NOT NULL);
                INSERT INTO jobs VALUES ('x','RENDER','s','a','0.1',50,'token',30,'{}','p','{}');
                INSERT INTO events VALUES (8,'x','RENDER','resume',10);
                INSERT INTO owner_reviews VALUES ('y','c',X'FF','h');
            """)
            self.assertEqual(version(db), 0)
            rows = [line for line in db.iterdump() if line.startswith("INSERT")]
        runner = Runner(self.root)
        with runner.snapshot() as db:
            self.assertEqual(version(db), 1)
            self.assertEqual([line for line in db.iterdump() if line.startswith("INSERT")], rows)
            self.assertEqual([r[2] for r in db.execute("PRAGMA index_info(event_cursor)")], ["job", "id"])
        before = self.jobs.read_bytes()
        Runner(self.root)
        self.assertEqual(self.jobs.read_bytes(), before)

    def test_concurrent_upgrade_preserves_drafts_and_optional_records(self):
        with closing(sqlite3.connect(self.drafts)) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE drafts (
                    id TEXT PRIMARY KEY, spec_json TEXT NOT NULL, spec_sha256 TEXT NOT NULL,
                    state TEXT NOT NULL CHECK (state = 'NEEDS_APPROVAL'));
                CREATE TABLE revision_links (
                    parent_job TEXT PRIMARY KEY, draft_id TEXT UNIQUE NOT NULL REFERENCES drafts(id),
                    payload BLOB NOT NULL, sha256 TEXT NOT NULL);
                CREATE TABLE approvals (id TEXT PRIMARY KEY, record BLOB NOT NULL);
                INSERT INTO drafts VALUES ('d','{}','hash','NEEDS_APPROVAL');
                INSERT INTO approvals VALUES ('a',X'FF');
                INSERT INTO revision_links VALUES ('p','d',X'00','hash');
            """)
            before = list(db.iterdump())
        self.concurrent_open(DraftStore, self.drafts)
        with DraftStore(self.drafts).connect() as db:
            self.assertEqual(version(db), 1)
            self.assertEqual(list(db.iterdump()), before)
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))

    @staticmethod
    def concurrent_open(constructor, path):
        start = Barrier(4)

        def open_registry():
            start.wait(timeout=10)
            constructor(path)

        with ThreadPoolExecutor(4) as pool:
            futures = [pool.submit(open_registry) for _ in range(4)]
            for future in futures:
                future.result(timeout=20)

    def test_pre_review_databases_gain_missing_tables_only_on_legacy_layouts(self):
        Runner(self.root)
        DraftStore(self.drafts)
        for file, table in ((self.jobs, "owner_reviews"), (self.drafts, "revision_links")):
            with closing(sqlite3.connect(file, isolation_level=None)) as db:
                db.execute("DROP TABLE " + table)
                db.execute("PRAGMA user_version=0")
        with Runner(self.root).snapshot() as db:
            self.assertEqual(version(db), 1)
            self.assertFalse(db.execute("SELECT * FROM owner_reviews").fetchall())
        self.assertIsNone(DraftStore(self.drafts).successor("missing"))
        with closing(sqlite3.connect(self.jobs, isolation_level=None)) as db:
            db.execute("DROP TABLE owner_reviews")
            db.execute("PRAGMA user_version=0")
            db.execute("INSERT INTO jobs(id,state,spec_hash,approval_hash,version) VALUES('a','BLOCKED','b','c','planned')")
        with self.assertRaisesRegex(ValueError, "owner_reviews"):
            Runner(self.root)

    def test_writer_between_migration_commit_and_wal_switch(self):
        enable = store._enable_wal
        with closing(sqlite3.connect(self.drafts, isolation_level=None)) as other:
            self.assertEqual(version(other), 0)

            def reserve(db):
                other.execute("BEGIN IMMEDIATE")
                self.assertEqual(version(other), 1)
                enable(db)

            with (patch.object(store, "_enable_wal", reserve),
                  patch.object(store, "sleep", side_effect=lambda _: other.commit()) as wait):
                DraftStore(self.drafts)
                wait.assert_called_once()
            self.assertEqual(other.execute("PRAGMA journal_mode").fetchone(), ("wal",))

    def test_legacy_nonreviewable_policies_preserved_together(self):
        Runner(self.root)
        with closing(sqlite3.connect(self.jobs, isolation_level=None)) as db:
            db.execute("PRAGMA user_version=0")
            db.execute("DROP TABLE owner_reviews")
            policies = ("0.1", "factory-0.3.0-pending", "factory-0.3.1", "factory-0.3.1-pending")
            for policy in policies:
                db.execute("INSERT INTO jobs(id,state,spec_hash,approval_hash,version) VALUES(?,'BLOCKED','b','c',?)",
                           (policy, policy))
        with Runner(self.root).snapshot() as db:
            self.assertCountEqual([r[0] for r in db.execute("SELECT version FROM jobs")], policies)
            self.assertFalse(db.execute("SELECT * FROM owner_reviews").fetchall())
        with closing(sqlite3.connect(self.jobs, isolation_level=None)) as db:
            db.execute("PRAGMA user_version=0")
            db.execute("DROP TABLE owner_reviews")
            db.execute("UPDATE jobs SET version='factory-0.3.1-planned' WHERE version='0.1'")
        with self.assertRaisesRegex(ValueError, "owner_reviews"):
            Runner(self.root)

    def test_concurrent_new_registries(self):
        self.concurrent_open(Runner, self.root)
        self.concurrent_open(DraftStore, self.drafts)
        for path in self.jobs, self.drafts:
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(version(db), 1)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_only_known_legacy_tables_may_lack_receipts(self):
        Runner(self.root)
        with closing(sqlite3.connect(self.jobs, isolation_level=None)) as db:
            db.execute("PRAGMA user_version=0")
            db.execute("DROP TABLE owner_reviews")
            db.execute("CREATE TABLE other (a TEXT)")
        with self.assertRaisesRegex(ValueError, "owner_reviews"):
            Runner(self.root)
        with closing(sqlite3.connect(self.jobs)) as db:
            self.assertEqual(version(db), 0)

    def test_future_or_incomplete_database_is_unchanged(self):
        for setup in ("PRAGMA user_version=2", "CREATE TABLE jobs (id TEXT)", "PRAGMA user_version=1"):
            for path, constructor, arg in [(self.jobs, Runner, self.root), (self.drafts, DraftStore, self.drafts)]:
                with self.subTest(sql=setup, file=path.name):
                    with closing(sqlite3.connect(path)) as db:
                        db.execute(setup)
                    before = path.read_bytes()
                    with self.assertRaisesRegex(ValueError, "schema"):
                        constructor(arg)
                    self.assertEqual(path.read_bytes(), before)
                    path.unlink()
