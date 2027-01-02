"""Local CLI records explicit consent. No HTTP or model approval capability."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from .agent_records import terms
from .contracts import ROOT, canonical, digest, validate
from .data import snapshot
from .store import DraftStore


# Keep approval v0.1 bytes immutable. An older grant has no compatible toolchain binding.
RENDER_CONTRACT = "factory-0.3.1"
AGENT_CONTRACT = "factory-0.3.1-agents"
VISUAL_CONTRACT = "factory-0.3.1-visual"


def _visual_terms(approval, spec, critic, repair, design):
    if design is not None:
        if not isinstance(design, dict) or design.get("version") not in ("design-1", "design-2") or not isinstance(design.get("options"), list):
            raise ValueError("Expected a print design offer")
        if not any(isinstance(item, dict) and item.get("spec_sha256") == approval["spec_sha256"]
                   and canonical(item.get("spec")) == canonical(spec) for item in design["options"]):
            raise ValueError("The chosen draft is outside this design offer")
    pin = digest(design) if design is not None else None
    return dict(design_sha256=pin, budget_sha256=digest(terms(approval, spec, critic, repair, 0, pin)))


class Approvals:
    def __init__(self, store: DraftStore, root=ROOT):
        self.store = store
        self.root = root
        with store.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, record BLOB NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS approval_contracts (
                approval_id TEXT PRIMARY KEY REFERENCES approvals(id), contract TEXT NOT NULL)""")

            db.execute("""CREATE TABLE IF NOT EXISTS visual_designs (
                grant_id TEXT PRIMARY KEY REFERENCES approvals(id), offer BLOB NOT NULL)""")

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

    def approve_agents(self, record, identity, *, critic, repair, visual=False, design=None, budget_sha256=None):
        """Wrap an approval of the draft with the agents, their models and the spending limit."""
        if not identity.strip():
            raise ValueError("Reviewer required")
        if not visual and (design is not None or budget_sha256 is not None):
            raise ValueError("Only visual grants can bind a design")
        extra = {}
        if visual:
            spec = self.store.get(record["draft_id"])["spec"]
            extra = _visual_terms(record, spec, critic, repair, design)
            if design is not None:
                # Direct Factory callers must pass the same reconstruction as
                # the budget CLI. Later worker checks verify the stored digest.
                from .design.offers import binding
                binding(design, record["spec_sha256"])
            if budget_sha256 is not None and budget_sha256 != extra["budget_sha256"]:
                raise ValueError("The confirmed budget differs from the grant")
        contract = VISUAL_CONTRACT if visual else AGENT_CONTRACT
        grant = validate("agents/approval-v2" if visual else "agents/approval", dict(
            id=uuid4().hex, version="agents-2" if visual else "agents-1", approval=validate("approval", record), **extra,
            agents=dict(critic=dict(model=critic), repair=dict(model=repair, moves=["alternates", "leaders"])),
            max_cost_usd=0, reviewer=identity, approved_at=datetime.now(timezone.utc).isoformat()))
        with self.store.connect() as db:
            db.execute("INSERT INTO approvals VALUES (?,?)", (grant["id"], canonical(grant)))
            db.execute("INSERT INTO approval_contracts VALUES (?,?)", (grant["id"], contract))
            if design is not None:
                db.execute("INSERT INTO visual_designs VALUES (?,?)", (grant["id"], canonical(design)))
        return grant

    def load(self, identifier):
        with self.store.connect() as db:
            row = db.execute("SELECT record FROM approvals WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ValueError("Unknown approval")
        return json.loads(row[0])

    def _stored(self, record, contract):
        with self.store.connect() as db:
            row = db.execute("SELECT 1 FROM approval_contracts WHERE approval_id=? AND contract=?",
                             (record["id"], contract)).fetchone()
        return bool(row) and canonical(self.load(record["id"])) == canonical(record)

    def verify_agents(self, spec, grant):
        """Check both permissions. Withdrawing the draft's approval also stops the agents."""
        try:
            visual = grant["version"] == "agents-2"
            validate("agents/approval-v2" if visual else "agents/approval", grant)
            contract = VISUAL_CONTRACT if visual else AGENT_CONTRACT
            if not self._stored(grant, contract) or not self.verify(spec, grant["approval"]):
                return False
            if visual:
                with self.store.connect() as db:
                    row = db.execute("SELECT offer FROM visual_designs WHERE grant_id=?", (grant["id"],)).fetchone()
                agents = grant["agents"]
                pins = _visual_terms(grant["approval"], spec, agents["critic"]["model"], agents["repair"]["model"],
                                     json.loads(row[0]) if row else None)
                return all(grant[k] == value for k, value in pins.items())
            return True
        except (ValueError, TypeError, KeyError):
            return False

    def verify(self, spec, record):
        try:
            validate("approval", record)
            if not self._stored(record, RENDER_CONTRACT) or digest(spec) != record["spec_sha256"]:
                return False
            stored = self.store.get(record["draft_id"])
            return bool(stored and stored["spec_sha256"] == record["spec_sha256"]
                        and digest(stored["spec"]) == record["spec_sha256"]
                        and digest(snapshot(spec, self.root)[0]) == record["source_sha256"])
        except (ValueError, TypeError, KeyError):
            return False
