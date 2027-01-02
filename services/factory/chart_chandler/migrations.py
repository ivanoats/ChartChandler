"""Version the two local SQLite schemas independently of job and MapSpec versions."""
import re


# SQLite stores these definitions without the original IF NOT EXISTS. Keep
# lazy feature tables (e.g. rubric scores and approvals) intact on upgrade.
JOBS = {
    "jobs": """CREATE TABLE jobs (
        id TEXT PRIMARY KEY, state TEXT NOT NULL, spec_hash TEXT NOT NULL,
        approval_hash TEXT NOT NULL, version TEXT NOT NULL, deadline REAL,
        lease TEXT, expires REAL, done TEXT DEFAULT '{}', pending TEXT,
        repairs TEXT DEFAULT '{}')""",
    "events": """CREATE TABLE events (
        id INTEGER PRIMARY KEY, job TEXT, state TEXT, detail TEXT, at REAL)""",
    "owner_reviews": """CREATE TABLE owner_reviews (
        job TEXT PRIMARY KEY REFERENCES jobs(id), candidate TEXT UNIQUE NOT NULL,
        payload BLOB NOT NULL, sha256 TEXT NOT NULL)""",
    "event_cursor": "CREATE INDEX event_cursor ON events(job,id)",
}
DRAFTS = {
    "drafts": """CREATE TABLE drafts (
        id TEXT PRIMARY KEY, spec_json TEXT NOT NULL, spec_sha256 TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state = 'NEEDS_APPROVAL'))""",
    "revision_links": """CREATE TABLE revision_links (
        parent_job TEXT PRIMARY KEY, draft_id TEXT UNIQUE NOT NULL REFERENCES drafts(id),
        payload BLOB NOT NULL, sha256 TEXT NOT NULL)""",
}


def _tokens(sql):
    # Ignore spacing but preserve literals, constraints and column order.
    return re.findall(r"'[^']*'|\w+|[^\s]", sql)


def _schema(db):
    return dict(db.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL"))


def _legacy_gap(db, name, existing):
    if name == "event_cursor":
        return True
    # Pre-review installations did not have these tables. Never reconstruct a
    # potentially lost receipt table in a ledger that could contain reviews.
    if name == "owner_reviews" and existing.keys() in ({"jobs", "events"}, {"jobs", "events", "event_cursor"}):
        return db.execute("""SELECT 1 FROM jobs WHERE version NOT IN
            ('0.1', 'factory-0.3.0-pending', 'factory-0.3.1', 'factory-0.3.1-pending') LIMIT 1""").fetchone() is None
    return name == "revision_links" and existing.keys() <= {"drafts", "approvals"}


def current(db, schema):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, 1):
        raise ValueError(f"Unsupported database schema version {version}")
    existing = _schema(db)
    if not existing and version == 0:
        return False
    for name, definition in schema.items():
        if version == 0 and name not in existing and _legacy_gap(db, name, existing):
            continue
        if _tokens(existing.get(name, "")) != _tokens(definition):
            raise ValueError(f"Unexpected database schema for {name}")
    return version == 1


def migrate(db, schema):
    """Recheck under BEGIN IMMEDIATE in case another opener upgraded first."""
    if not db.in_transaction:
        raise RuntimeError("Migration requires a transaction")
    if current(db, schema):
        return
    existing = _schema(db)
    for name, definition in schema.items():
        if name not in existing:
            db.execute(definition)
    db.execute("PRAGMA user_version=1")
