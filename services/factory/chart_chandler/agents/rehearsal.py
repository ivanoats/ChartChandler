"""Simulate concurrent reservations in one factory registry. No dispatch or spending."""
from contextlib import contextmanager
from datetime import datetime
import re
import sqlite3
from uuid import uuid4

from ..approval import RENDER_CONTRACT
from ..contracts import canonical, digest
from .budget import propose

MICROS = 1_000_000
MAX_AMOUNT = 2**63 - 1


class BudgetBusy(RuntimeError):
    """The registry was busy. Look up the request before making another attempt."""


class DuplicateRequest(ValueError):
    """This exact request already has a reservation. Recover the existing receipt."""


@contextmanager
def _write(store):
    try:
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db
    except sqlite3.OperationalError as exc:
        if getattr(exc, "sqlite_errorcode", 0) & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise BudgetBusy("Budget registry busy. Check the existing request before retrying.") from exc
        raise


def _amount(value, *, minimum=1, maximum=MAX_AMOUNT):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Amount must be an integer within the rehearsal limits")
    return value


def _request(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("Expected a request digest")
    return value


def _terms(factory, decision, expected, role, model, design):
    """Rebuild the positive planning decision without ever calling confirm or creating a grant."""
    if not isinstance(decision, dict) or decision.get("executable") is not False:
        raise ValueError("Expected a non-executable budget decision")
    try:
        reviewer = decision["reviewer"]
        confirmed = decision["confirmed_at"]
        proposal = decision["proposal"]
        models = proposal["models"]
        approval = proposal["approval_id"]
        cap = _amount(proposal["max_cost_usd"], maximum=MAX_AMOUNT // MICROS)
        if (not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(approval, str)
                or datetime.fromisoformat(confirmed).tzinfo is None):
            raise ValueError("Invalid decision metadata")
        fresh = propose(factory, approval, models["critic"], models["repair"], cap, design=design)
    except (KeyError, TypeError) as exc:
        raise ValueError("Malformed budget decision") from exc
    record = dict(version="budget-decision-1", executable=False, reviewer=reviewer, confirmed_at=confirmed, **fresh)
    if expected != fresh["sha256"] or canonical(record) != canonical(decision):
        raise ValueError("Decision differs from the pinned proposal")
    if role not in ("critic", "repair") or model != models[role]:
        raise ValueError("Unexpected role or model")
    return approval, cap * MICROS, digest(record)


class BudgetRehearsal:
    """A single fixed pool per registry. Each draft approval stands for one simulated job."""

    def __init__(self, factory, total_usd):
        self.factory = factory
        self.limit = _amount(total_usd, maximum=MAX_AMOUNT // MICROS) * MICROS
        with _write(factory.store) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS simulated_budget (
                id INTEGER PRIMARY KEY CHECK (id=1), limit_microusd INTEGER NOT NULL CHECK (limit_microusd>0))""")
            db.execute("""CREATE TABLE IF NOT EXISTS simulated_turns (
                receipt TEXT PRIMARY KEY, approval TEXT NOT NULL, decision TEXT NOT NULL,
                request TEXT NOT NULL, role TEXT NOT NULL, model TEXT NOT NULL,
                ceiling INTEGER NOT NULL CHECK (ceiling>0),
                final INTEGER CHECK (final BETWEEN 0 AND ceiling),
                UNIQUE (approval,request))""")
            db.execute("INSERT OR IGNORE INTO simulated_budget VALUES (1,?)", (self.limit,))
            self._check_limit(db)

    def _check_limit(self, db):
        if db.execute("SELECT limit_microusd FROM simulated_budget WHERE id=1").fetchone() != (self.limit,):
            raise ValueError("Registry has a different rehearsal limit")

    def _status(self, db):
        self._check_limit(db)
        held, spent = db.execute("""SELECT COALESCE(SUM(CASE WHEN final IS NULL THEN ceiling END),0),
                                   COALESCE(SUM(final),0) FROM simulated_turns""").fetchone()
        return dict(limit_microusd=self.limit, held_microusd=held, spent_microusd=spent,
                    available_microusd=self.limit-held-spent, simulated=True, live_calls=False)

    def status(self):
        with self.factory.store.connect() as db:
            return self._status(db)

    def reserve(self, decision, expected, role, model, request_sha256, ceiling_microusd, *, design=None):
        """Charge the worst case exactly once. An unknown outcome keeps the entire hold."""
        ceiling = _amount(ceiling_microusd)
        _request(request_sha256)
        approval, cap, pin = _terms(self.factory, decision, expected, role, model, design)
        with _write(self.factory.store) as db:
            # The validated draft is immutable. Recheck withdrawal under the write lock.
            if not db.execute("SELECT 1 FROM approval_contracts WHERE approval_id=? AND contract=?",
                              (approval, RENDER_CONTRACT)).fetchone():
                raise ValueError("The draft approval was withdrawn")
            if db.execute("SELECT 1 FROM simulated_turns WHERE approval=? AND decision<>?",
                          (approval, pin)).fetchone():
                raise ValueError("Reload the original budget decision")
            existing = db.execute("SELECT role,model,ceiling FROM simulated_turns WHERE approval=? AND request=?",
                                  (approval, request_sha256)).fetchone()
            if existing == (role, model, ceiling):
                raise DuplicateRequest("A repeated request must use the existing receipt")
            if existing:
                raise ValueError("Request digest reused with different terms")
            used, = db.execute("SELECT COALESCE(SUM(COALESCE(final,ceiling)),0) FROM simulated_turns WHERE approval=?",
                               (approval,)).fetchone()
            if ceiling > cap-used or ceiling > self._status(db)["available_microusd"]:
                raise ValueError("Reservation exceeds job or shared rehearsal limit")
            receipt = "simulated-" + uuid4().hex
            db.execute("""INSERT INTO simulated_turns (receipt,approval,decision,request,role,model,ceiling)
                          VALUES (?,?,?,?,?,?,?)""", (receipt, approval, pin, request_sha256, role, model, ceiling))
        return receipt

    def lookup(self, approval_id, request_sha256):
        """Recover a receipt after losing the commit acknowledgement, without reserving again."""
        if not isinstance(approval_id, str) or not approval_id:
            raise ValueError("Expected a draft approval ID")
        with self.factory.store.connect() as db:
            self._check_limit(db)
            row = db.execute("""SELECT receipt,role,model,ceiling,final,decision FROM simulated_turns
                                WHERE approval=? AND request=?""", (approval_id, _request(request_sha256))).fetchone()
        if row is None:
            return None
        return dict(receipt=row[0], role=row[1], model=row[2], ceiling_microusd=row[3], final_microusd=row[4],
                    decision_sha256=row[5], simulated=True)

    def settle(self, receipt, cost_microusd):
        """Replaying a simulated final amount is safe. An estimate must never release a hold."""
        if not isinstance(receipt, str):
            raise ValueError("Expected a rehearsal receipt")
        with _write(self.factory.store) as db:
            self._check_limit(db)
            row = db.execute("SELECT ceiling,final FROM simulated_turns WHERE receipt=?", (receipt,)).fetchone()
            if not row:
                raise ValueError("Unknown rehearsal receipt")
            ceiling, final = row
            cost = _amount(cost_microusd, minimum=0, maximum=ceiling)
            if final is not None and cost != final:
                raise ValueError("Different amount already settled")
            db.execute("UPDATE simulated_turns SET final=? WHERE receipt=?", (cost, receipt))
