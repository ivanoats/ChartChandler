"""Local CLI records explicit consent. No HTTP or model approval capability."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from .contracts import ROOT, canonical, digest, validate
from .data import snapshot
from .store import DraftStore


# Keep approval v0.1 bytes immutable. An older grant has no compatible toolchain binding.
RENDER_CONTRACT = "factory-0.3.1"


class Approvals:
    def __init__(self, store: DraftStore, root=ROOT):
        self.store = store
        self.root = root
        with store.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, record BLOB NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS approval_contracts (
                approval_id TEXT PRIMARY KEY REFERENCES approvals(id), contract TEXT NOT NULL)""")

    def approve(self, draft_id, expected_hash, identity):
        draft = self.store.get(draft_id)
        if not draft or draft["spec_sha256"] != expected_hash or digest(draft["spec"]) != expected_hash:
            raise ValueError("Draft or reviewed hash mismatch")
        if not identity.strip():
            raise ValueError("Reviewer required")
        spec = draft["spec"]
        if spec["status"] != "draft":
            raise ValueError("Expected registered draft")
        sources, _ = snapshot(spec, self.root)
        # The server preserves the exact reviewed draft. Approval is a separate record.
        record = validate("approval", dict(
            id=uuid4().hex, version="0.1", draft_id=draft_id, spec_sha256=expected_hash,
            source_sha256=digest(sources), max_cost_usd=0, reviewer=identity,
            approved_at=datetime.now(timezone.utc).isoformat()))
        with self.store.connect() as db:
            db.execute("INSERT INTO approvals VALUES (?,?)", (record["id"], canonical(record)))
            db.execute("INSERT INTO approval_contracts VALUES (?,?)", (record["id"], RENDER_CONTRACT))
        return record

    def load(self, identifier):
        with self.store.connect() as db:
            row = db.execute("SELECT record FROM approvals WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ValueError("Unknown approval")
        return json.loads(row[0])

    def verify(self, spec, record):
        try:
            validate("approval", record)
            if (canonical(self.load(record["id"])) != canonical(record)
                    or digest(spec) != record["spec_sha256"]):
                return False
            with self.store.connect() as db:
                if not db.execute("SELECT 1 FROM approval_contracts WHERE approval_id=? AND contract=?",
                                  (record["id"], RENDER_CONTRACT)).fetchone():
                    return False
            stored = self.store.get(record["draft_id"])
            return bool(stored and stored["spec_sha256"] == record["spec_sha256"]
                        and digest(stored["spec"]) == record["spec_sha256"]
                        and digest(snapshot(spec, self.root)[0]) == record["source_sha256"])
        except (ValueError, TypeError, KeyError):
            return False
