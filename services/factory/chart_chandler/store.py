"""Local draft registry. Reviewed draft bytes never change."""
from . import migrations
from .contracts import canonical, digest, validate, semantics
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4


def _enable_wal(db):
    # An opener that saw version zero may hold a write reservation between
    # our migration and this exclusive transition. SQLite can return BUSY
    # immediately when upgrading the lock, even with a busy timeout.
    deadline = monotonic() + 5
    while True:
        try:
            mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_BUSY or monotonic() >= deadline:
                raise
            sleep(.025)
        else:
            if mode != "wal":
                raise sqlite3.OperationalError("Draft registry requires WAL")
            return


class DraftStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            if not migrations.current(db, migrations.DRAFTS):
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    migrations.migrate(db, migrations.DRAFTS)
            _enable_wal(db)

    @contextmanager
    def connect(self):
        # A connection per operation avoids sharing a connection across threads.
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _link(db, *, job=None, draft=None):
        row = db.execute("""SELECT parent_job, draft_id, payload, sha256, spec_json, spec_sha256
                            FROM revision_links LEFT JOIN drafts ON drafts.id = draft_id
                            WHERE parent_job = ? OR draft_id = ?""", (job, draft)).fetchone()
        if not row:
            return None
        parent, identifier, raw, checksum, spec, spec_hash = row
        link = json.loads(raw)
        if (digest(link) != checksum or link["draft_id"] != identifier or link["parent_job"] != parent or not spec
                or link["spec_sha256"] != spec_hash or digest(json.loads(spec)) != spec_hash):
            raise ValueError("Revision history changed")
        return link

    def successor(self, job):
        with self.connect() as db:
            return self._link(db, job=job)

    def revision(self, draft):
        with self.connect() as db:
            return self._link(db, draft=draft)

    def create(self, spec: dict, *, revision=None) -> dict:
        if spec.get("status") != "draft":
            raise ValueError("Register a draft before approval.")
        validate("mapspec", spec)
        semantics(spec)
        if spec["id"].startswith("planned-"):
            from .intake.bridge import resolve
            resolve(spec)
        raw = canonical(spec).decode()
        item = {"id": uuid4().hex, "spec_sha256": digest(spec),
                "state": "NEEDS_APPROVAL", "spec": spec}
        with self.connect() as db:
            if revision is not None:
                if revision["spec_sha256"] != item["spec_sha256"]:
                    raise ValueError("Revision must bind the new draft")
                db.execute("BEGIN IMMEDIATE")
                parent = revision["parent_job"]
                link = self._link(db, job=parent)
                if link:
                    item["id"] = link.pop("draft_id")
                    if link != revision:
                        raise ValueError("A different revision already answers this request")
                    return item
            db.execute("INSERT INTO drafts VALUES (?, ?, ?, ?)",
                       (item["id"], raw, item["spec_sha256"], item["state"]))
            if revision is not None:
                link = dict(draft_id=item["id"], **revision)
                db.execute("INSERT INTO revision_links VALUES (?,?,?,?)",
                           (parent, item["id"], canonical(link), digest(link)))
        return item

    def list(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT id, spec_sha256, state, spec_json FROM drafts ORDER BY rowid").fetchall()
        return [{"id": i, "spec_sha256": h, "state": s, "spec": json.loads(j)}
                for i, h, s, j in rows]

    def get(self, identifier: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT id, spec_sha256, state, spec_json FROM drafts WHERE id = ?", (identifier,)).fetchone()
        if row is None:
            return None
        i, h, s, j = row
        return {"id": i, "spec_sha256": h, "state": s, "spec": json.loads(j)}
