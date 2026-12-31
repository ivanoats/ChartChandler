"""S14 replay spike for completed S9 evidence, isolated from the execution ledger.

This journal records already-produced artifacts and decisions. It cannot invoke
adapters, issue decisions, change job state, package or publish. Callers supply
trusted pins and roots again on each replay, including for every prior attempt.
"""
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import sqlite3

from chart_chandler.contracts import canonical, digest, validate
from chart_chandler.s9 import Evidence, check_bundle


@dataclass(frozen=True)
class Attempt:
    documents: dict
    evidence: Evidence
    artifacts: Path


def _records(spec, approval, attempts, authority, references):
    """Revalidate all inputs from outside SQLite before trusting any checkpoint."""
    validate("mapspec", spec)
    limits = spec["limits"]
    if len(attempts) - 1 > min(2, limits["max_repairs_per_stage"], limits["max_repairs_total"]):
        raise ValueError("Render repair limit exceeded")

    trace = []
    seen_ids, seen_files = set(), set()
    last = decision = None
    for number, attempt in enumerate(attempts):
        if not isinstance(attempt.evidence, Evidence):
            raise ValueError("Trusted evidence required")
        docs = attempt.documents
        check_bundle(spec, approval, docs, authority=authority, evidence=attempt.evidence,
                     artifacts=attempt.artifacts, references=references)
        candidate = docs["candidate-manifest"]
        qa, review, run = docs["qa-report"], docs["review-decision"], docs["run-manifest"]
        start = datetime.fromisoformat(run["started_at"])
        end = datetime.fromisoformat(run["ended_at"])
        # S9 checks each attempt's duration. Repairs must also fit one original budget.
        if number == 0:
            run_id, first = run["run_id"], start
            scope = attempt.evidence.scope
            design = digest(docs["design-plan"])
        elif (run["run_id"] != run_id or attempt.evidence.scope != scope
              or digest(docs["design-plan"]) != design or decision != "repair" or start < last):
            raise ValueError("Invalid repair scope, decision or chronology")
        if (end - first).total_seconds() > limits["max_runtime_seconds"]:
            raise ValueError("Original run budget exhausted")
        last, decision = end, review["decision"]

        identity = candidate["attempt_id"]
        ids = {(k, docs[k]["id"]) for k in ("candidate-manifest", "qa-report", "review-decision")}
        ids.add(("attempt", identity))
        files = digest({a["path"]: a["sha256"] for a in candidate["artifacts"]})
        if seen_ids & ids or files in seen_files:
            raise ValueError("Reused attempt, artifact set or evidence identity")
        seen_ids.update(ids)
        seen_files.add(files)

        # Freezing the whole binding at selection prevents switching the candidate,
        # evaluator or reviewer between partial commits, even with new external pins.
        selection = dict(spec=spec, approval=approval, pins=asdict(attempt.evidence),
                         choice=candidate["selection"], inputs={k: docs[k] for k in (
                             "mapplan", "intent-ledger", "source-manifest", "reference-catalog",
                             "style-profile", "design-plan")})
        for stage, data in (("selection", selection), ("render", candidate), ("qa", qa),
                            ("review", dict(review=review, run=run))):
            trace.append((identity, stage, canonical(data)))
    return run_id, trace, decision


class ReviewJournal:
    """A separate, local SQLite file. Every read of a result requires full replay."""

    def __init__(self, path: Path):
        self.path = path
        with self._transaction() as db:
            tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables and tables != {"review_runs", "review_history"}:
                raise ValueError("Expected an isolated review journal")
            db.execute("""CREATE TABLE IF NOT EXISTS review_runs(
                run TEXT PRIMARY KEY, checkpoint_count INTEGER NOT NULL DEFAULT 0,
                cancelled INTEGER NOT NULL DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS review_history(
                run TEXT NOT NULL, ordinal INTEGER NOT NULL, attempt TEXT NOT NULL,
                stage TEXT NOT NULL, payload BLOB NOT NULL,
                PRIMARY KEY(run,ordinal), UNIQUE(run,attempt,stage))""")

    @contextmanager
    def _transaction(self):
        if self.path.is_symlink():
            raise ValueError("Linked journal")
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            # The write lock is the claim. There are no asynchronous side effects
            # to lease across transactions, and process death releases the lock.
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def cancel(self, run_id: str):
        """Permanently stop this replay, preserving even partial checkpoints."""
        with self._transaction() as db:
            db.execute("""INSERT INTO review_runs(run,cancelled) VALUES(?,1)
                ON CONFLICT(run) DO UPDATE SET cancelled=1""", (run_id,))

    def replay(self, spec, approval, documents, *, authority, evidence: Evidence,
               artifacts: Path, references: Path, previous: tuple[Attempt, ...] = ()):
        """Reconcile one completed attempt. Earlier repairs must already be recorded.

        The final decision field describes the external record, including negative
        decisions. No replay ever produces an acceptance or a new authorization.
        """
        attempts = (*previous, Attempt(documents, evidence, artifacts))
        while True:
            with self._transaction() as db:
                run, trace, decision = _records(spec, approval, attempts, authority, references)
                db.execute("INSERT OR IGNORE INTO review_runs(run) VALUES(?)", (run,))
                count, cancelled = db.execute(
                    "SELECT checkpoint_count,cancelled FROM review_runs WHERE run=?", (run,)).fetchone()
                if cancelled:
                    raise ValueError("Replay cancelled")
                history = db.execute("""SELECT ordinal,attempt,stage,payload FROM review_history
                    WHERE run=? ORDER BY ordinal""", (run,)).fetchall()
                expected = [(i, *record) for i, record in enumerate(trace)]
                if count != len(history) or history != expected[:count] or count < len(trace) - 4:
                    raise ValueError("Missing, stale or inconsistent journal history")
                if count == len(trace):
                    return dict(run_id=run, accepted=False, decision=decision, attempts=len(attempts),
                                checkpoints=[dict(attempt=a, stage=s, sha256=sha256(data).hexdigest())
                                             for a, s, data in trace])
                db.execute("INSERT INTO review_history VALUES(?,?,?,?,?)", (run, *expected[count]))
                db.execute("UPDATE review_runs SET checkpoint_count=checkpoint_count+1 WHERE run=?", (run,))
