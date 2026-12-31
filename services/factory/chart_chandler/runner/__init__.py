"""Single-host, local-only job worker. Callbacks are trusted deterministic adapters."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from uuid import uuid4

STAGES = {"source": "SOURCING", "design": "DESIGNING", "render": "RENDERING", "evaluate": "EVALUATING"}
PLANNED_VERSION = "factory-0.3.1-planned"
ATTEMPT = ("render", "candidate", "evaluate", "evidence")
PENDING_VERSION = "factory-0.3.1-pending"
PENDING_STAGES = {
    "source": "SOURCING", "design": "DESIGNING", "selection": "SELECTING",
    "render": "RENDERING", "candidate": "RECORDING", "evaluate": "EVALUATING",
    "evidence": "REVIEW_PENDING",
}
AGENT_VERSION = "factory-0.3.1-agents"
AGENT_ATTEMPT = (*ATTEMPT, "critique", "choice")
AGENT_STAGES = {**PENDING_STAGES, "critique": "CRITIQUING", "choice": "CHOOSING"}
# Jobs that archive whole attempts: every stage, then the ones each attempt repeats.
PLANNED = {PLANNED_VERSION: (PENDING_STAGES, ATTEMPT), AGENT_VERSION: (AGENT_STAGES, AGENT_ATTEMPT)}
TERMINAL = {"PACKAGED", "BLOCKED", "FAILED", "CANCELLED"}
_ACTIVE = ContextVar("current_worker", default=None)


class Blocked(ValueError):
    """Permanent policy or input failure."""


class TransientError(Exception):
    """Only this explicit class permits a bounded local retry."""


class Busy(RuntimeError):
    """An unexpired lease is already held or this worker lost its lease."""


@dataclass
class _Claim:
    worker: Runner
    job: str
    token: str
    expires: float
    deadline: float
    stop: threading.Event = field(default_factory=threading.Event)

    def acquire(self, operation):
        """Retry a SQLite lock boundary only. Never replay events, renames or callbacks."""
        while True:
            try:
                return operation()
            except sqlite3.OperationalError as error:
                if not _locked(error):
                    raise
                remaining = self.expires - time.time()
                if remaining <= 0 or self.stop.wait(min(.025, remaining)) or time.time() >= self.expires:
                    raise Busy("lease lost") from error


def checkpoint():
    """Cooperative cancellation and deadline check for adapters."""
    if active := _ACTIVE.get():
        with active.worker._read() as db:
            active.worker._owned(db, active.job, active.token)


def time_left() -> float:
    """Seconds before the approved time limit ends the active job."""
    active = _ACTIVE.get()
    if active is None:
        raise RuntimeError("no active job")
    return active.deadline - time.time()


def wait_process(process: subprocess.Popen, grace: float = 2) -> int:
    """Wait for a trusted local child with no PIPEs. Stop it on cancellation."""
    try:
        while True:
            checkpoint()
            try:
                return process.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                continue
    except BaseException:
        process.terminate()
        try:
            process.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        raise


def _bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def _locked(error):
    return (isinstance(error, sqlite3.OperationalError)
            and getattr(error, "sqlite_errorcode", 0) & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED))


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path, raw):
    with path.open("xb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())


def _checked(path):
    if path.is_symlink():
        raise Blocked("symlink")
    return path


def _hashes(folder, sync=False):
    result = {}
    for file in _checked(folder).rglob("*"):
        if _checked(file).is_dir():
            if sync:
                _sync_dir(file)
            continue
        if not file.is_file() or file.stat().st_nlink != 1:
            raise Blocked("unsupported file")
        with file.open("rb") as handle:
            result[file.relative_to(folder).as_posix()] = hashlib.file_digest(handle, "sha256").hexdigest()
            if sync:
                os.fsync(handle.fileno())
    if not result:
        raise Blocked("empty stage")
    if sync:
        _sync_dir(folder)
    return result


def _blocking_checks(report, required):
    """Recheck the independent gate even if an adapter claims success."""
    if not isinstance(report, dict) or report.get("version") != "0.1" or type(report.get("accepted")) is not bool:
        return None
    if set(report) != {"version", "checks", "accepted"} or not isinstance(report.get("checks"), list) or not required:
        return None
    seen = set()
    blocking = {}
    for check in report["checks"]:
        if not isinstance(check, dict) or len(check) != 7 or any(
            not isinstance(check.get(k), str) or not check[k].strip()
            for k in ("id", "observation", "expected", "evidence", "tolerance")
        ):
            return None
        key = check["id"]
        if key in seen or check.get("severity") not in ("blocking", "advisory"):
            return None
        seen.add(key)
        verdict = check.get("verdict")
        if verdict not in ("pass", "fail", "unverified", "not_applicable"):
            return None
        if check["severity"] == "blocking":
            blocking[key] = verdict
    return blocking if set(required) <= blocking.keys() else None


def _correction(spec, report, required, repair, number, manifests, records):
    checks = _blocking_checks(report, required)
    if not checks or report["accepted"] or "fail" not in checks.values():
        return None
    overrides = repair(spec, report, number)
    if overrides is None:
        return None
    if not isinstance(overrides, dict) or not overrides:
        raise Blocked("invalid repair")
    pins = {("evaluation" if k == "evaluate" else k) + "_manifest": manifests[k] for k in records}
    return dict(round=number, overrides=json.loads(_bytes(overrides)), blocking=sorted(checks),
                failures=sorted(k for k, v in checks.items() if v == "fail"), **pins)


def _can_spend(limits, repairs, stage):
    return (repairs.get(stage, 0) < min(2, limits["max_repairs_per_stage"])
            and sum(repairs.values()) < min(5, limits["max_repairs_total"]))


def _history(done):
    return [item["decision"] for name, item in done.items() if name.startswith("evaluate-")]


class Runner:
    def __init__(self, runs: Path, *, lease_seconds=30):
        self.runs = _checked(runs).resolve()
        self.runs.mkdir(parents=True, exist_ok=True)
        self.path = _checked(self.runs / "jobs.sqlite3")
        self.lease = lease_seconds
        # Opening an existing ledger must not queue behind a writer.
        with self._read() as db:
            names = {row["name"] for row in db.execute("SELECT name FROM sqlite_master")}
        if {"jobs", "events", "owner_reviews", "event_cursor"} <= names:
            return
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, state TEXT NOT NULL, spec_hash TEXT NOT NULL,
                approval_hash TEXT NOT NULL, version TEXT NOT NULL, deadline REAL,
                lease TEXT, expires REAL, done TEXT DEFAULT '{}', pending TEXT,
                repairs TEXT DEFAULT '{}')""")
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, job TEXT, state TEXT, detail TEXT, at REAL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS owner_reviews (
                job TEXT PRIMARY KEY REFERENCES jobs(id), candidate TEXT UNIQUE NOT NULL,
                payload BLOB NOT NULL, sha256 TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS event_cursor ON events(job,id)")

    @contextmanager
    def _open(self, begin, timeout):
        claim = _ACTIVE.get()
        if claim and claim.worker is not self:
            claim = None
        with closing(sqlite3.connect(self.path, timeout=0 if claim else timeout, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            if begin == "BEGIN":
                db.execute("PRAGMA query_only=ON")
            if not claim:
                db.execute(begin)
                with db:
                    yield db
                return

            # SQLite's default timeout may exceed a live worker's remaining lease.
            # BEGIN IMMEDIATE reserves a writer. A deferred read takes its shared
            # lock only on the first SELECT, which can encounter an exclusive lock.
            claim.acquire(lambda: db.execute(begin))
            if begin == "BEGIN":
                claim.acquire(lambda: db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone())
                yield db
                return
            yield db

            def commit():
                # A concurrent reader can block COMMIT even after a successful
                # rename. The reserved writer lock fences other owners until
                # commit or rollback. Closing on expiry rolls back the pending SQL.
                now = time.time()
                if now >= claim.expires:
                    raise Busy("lease lost")
                if now >= claim.deadline and self._row(db, claim.job)["state"] not in ("FAILED", "BLOCKED"):
                    raise Blocked("runtime exhausted")
                db.commit()

            claim.acquire(commit)

    @contextmanager
    def _transaction(self):
        """Reserve the ledger for a short write. Never assess files or evidence in here."""
        with self._open("BEGIN IMMEDIATE", max(5, self.lease)) as db:
            yield db

    @contextmanager
    def _read(self):
        """Read one consistent state without waiting for a writer to finish its work.

        An open read delays a commit, so copy the rows out and leave promptly.
        """
        with self._open("BEGIN", 5) as db:
            yield db

    @contextmanager
    def snapshot(self):
        """Copy the ledger into memory for a long assessment. Holds no lock while in use.

        Recheck anything that authorizes a write inside the write transaction.
        """
        with closing(sqlite3.connect(":memory:")) as copy:
            with closing(sqlite3.connect(self.path)) as live:
                live.backup(copy)
            copy.row_factory = sqlite3.Row
            yield copy

    @staticmethod
    def _row(db, job):
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if row is None:
            raise KeyError(job)
        return row

    @staticmethod
    def _event(db, job, state, detail):
        db.execute("UPDATE jobs SET state=? WHERE id=?", (state, job))
        db.execute("INSERT INTO events(job,state,detail,at) VALUES(?,?,?,?)", (job, state, detail, time.time()))
        if state in TERMINAL:
            db.execute("UPDATE jobs SET lease=NULL, expires=NULL WHERE id=?", (job,))

    def enqueue(self, spec: dict, approval: dict, *, version="0.1") -> str:
        """Store a preverified pair. The worker verifies both again on every claim."""
        limits = spec["limits"]
        if (not isinstance(approval, dict) or spec.get("synthetic") is not True
                or any(type(value) not in (int, float) or value != 0
                       for value in (limits.get("max_cost_usd"), approval.get("max_cost_usd")))):
            raise Blocked("only approved zero-cost synthetic runs")
        job = uuid4().hex
        path = self.runs / job
        path.mkdir(mode=0o700)
        (path / "attempts").mkdir()
        if version == PENDING_VERSION or version in PLANNED:
            (path / "staging").mkdir()
        spec_raw, approval_raw = _bytes(spec), _bytes(approval)
        _write(path / "spec.json", spec_raw)
        _write(path / "approval.json", approval_raw)
        _sync_dir(path)
        _sync_dir(self.runs)
        with self._transaction() as db:
            db.execute("""INSERT INTO jobs(id,state,spec_hash,approval_hash,version,deadline)
                          VALUES(?,?,?,?,?,?)""", (job, "APPROVED", _digest(spec_raw), _digest(approval_raw),
                                                  version, time.time() + min(1200, limits["max_runtime_seconds"])))
            self._event(db, job, "APPROVED", "queued")
        return job

    def recent(self):
        with self._read() as db:
            rows = db.execute("SELECT id, state, spec_hash, done FROM jobs ORDER BY rowid DESC LIMIT 50")
            return [{"id":r["id"], "state":r["state"], "spec_sha256":r["spec_hash"],
                     "completed":list(json.loads(r["done"]))} for r in rows]

    def artifact(self, job, stage, name):
        """Read a checkpointed file only when its original ledger digest still matches."""
        with self._read() as db:
            item = json.loads(self._row(db, job)["done"])[stage]
        base = _checked(_checked(self.runs / job) / "attempts")
        folder = _checked(base / item["key"])
        raw = _checked(folder / "manifest.json").read_bytes()
        if _digest(raw) != item["manifest"]:
            raise Blocked("manifest mismatch")
        expected = json.loads(raw)["files"][name]
        path = _checked(folder / "artifacts")
        for part in Path(name).parts:
            path = _checked(path / part)
        data = path.read_bytes()
        if _digest(data) != expected:
            raise Blocked("artifact changed")
        return data

    def version(self, job):
        """Read the execution contract fixed at enqueue time."""
        with self._read() as db:
            return self._row(db, job)["version"]

    def status(self, job):
        with self._read() as db:
            row = self._row(db, job)
            done = json.loads(row["done"])
            result = {"id": job, "state": row["state"], "repairs": json.loads(row["repairs"]),
                      "outputs": {stage: f"{job}/attempts/{item['key']}/artifacts"
                                  for stage, item in done.items()}}
            if decisions := _history(done):
                result["decisions"] = decisions
            return result

    def events(self, job, after=0):
        with self._read() as db:
            self._row(db, job)
            return [dict(r) for r in db.execute("SELECT * FROM events WHERE job=? AND id>? ORDER BY id", (job, after))]

    def cancel(self, job):
        with self._transaction() as db:
            if self._row(db, job)["state"] not in TERMINAL:
                self._event(db, job, "CANCELLED", "cancel requested")

    def _owned(self, db, job, token, *, check_time=True):
        row = self._row(db, job)
        if row["lease"] != token or row["expires"] <= time.time():
            raise Busy("lease lost")
        if check_time and row["deadline"] <= time.time():
            raise Blocked("runtime exhausted")
        return row

    def _pulse(self, claim):
        context = _ACTIVE.set(claim)
        try:
            interval = self.lease / 3
            while True:
                # Expiry was calculated before COMMIT. A shared reader can
                # consume the first interval of the claim or any renewal.
                remaining = claim.expires - time.time()
                if claim.stop.wait(max(0, min(interval, remaining - 2 * interval))):
                    return
                with self._transaction() as db:
                    self._owned(db, claim.job, claim.token)
                    expires = time.time() + self.lease
                    db.execute("UPDATE jobs SET expires=? WHERE id=?", (expires, claim.job))
                # Only a durable heartbeat can extend the worker's wait budget.
                claim.expires = expires
        except (Busy, Blocked):
            return
        finally:
            _ACTIVE.reset(context)

    def run(self, job_id, stages, *, verify, version="0.1", repair=None, verify_evidence=None):
        """Optional trusted policy repair(spec, report, round_number) returns JSON overrides or None.

        Round numbers start at one. The policy must be deterministic and side-effect free.
        It owns the allowlist of presentation options. Only the render callback receives
        the overrides, as repair=, and every revised candidate goes through fresh QA.

        PENDING_VERSION requires verify_evidence(spec, inputs) to validate the
        complete checkpoint set. This path cannot repair or approve a candidate.
        PLANNED_VERSION also preserves each complete attempt before any repair.
        AGENT_VERSION adds two stages to each attempt that record what the agents
        said. They and verify_evidence receive the earlier overrides as history=,
        and repair reads the recorded choice from inputs=. It never calls a model.
        Neither evidence pipeline may package a deliverable.
        """
        job, token = job_id, uuid4().hex
        with self._transaction() as db:
            row = self._row(db, job)
            if row["state"] not in TERMINAL:
                if row["lease"] and row["expires"] > time.time():
                    raise Busy("already claimed")
                if row["version"] in PLANNED and row["lease"] and row["pending"] is None:
                    last = db.execute("SELECT detail FROM events WHERE job=? ORDER BY id DESC LIMIT 1",
                                      (job,)).fetchone()
                    if last and last["detail"] in {"queued", "checkpoint", "repair", "resume"}:
                        # A handoff between stages has neither a retry to charge
                        # nor an intent to recover. It still disqualifies a clean run.
                        self._event(db, job, row["state"], "resume")
                claim = _Claim(self, job, token, time.time() + self.lease, row["deadline"])
                db.execute("UPDATE jobs SET lease=?, expires=? WHERE id=?", (token, claim.expires, job))
        if row["state"] in TERMINAL:
            return self.status(job)
        heartbeat = threading.Thread(target=self._pulse, args=(claim,), daemon=True)
        heartbeat.start()
        context = _ACTIVE.set(claim)
        try:
            try:
                while row is not None:
                    row = self._work(row, token, stages, verify, version, repair, verify_evidence)
            except Busy:
                raise
            except Exception as error:
                if _locked(error):
                    # A busy database says nothing about the job. Leave it resumable.
                    raise Busy("database is locked") from error
                with self._transaction() as db:
                    self._owned(db, job, token, check_time=False)
                    state = "BLOCKED" if isinstance(error, (ValueError, PermissionError)) else "FAILED"
                    self._event(db, job, state, type(error).__name__)
        except Busy:
            if self.status(job)["state"] != "CANCELLED":
                raise
        finally:
            _ACTIVE.reset(context)
            claim.stop.set()
            heartbeat.join()
        return self.status(job)

    def _work(self, row, token, stages, verify, version, repair, verify_evidence):
        job = row["id"]
        base = _checked(self.runs / job)
        attempts = _checked(base / "attempts")
        raw = _checked(base / "spec.json").read_bytes()
        approval = _checked(base / "approval.json").read_bytes()
        if (row["version"] != version or _digest(raw) != row["spec_hash"]
                or _digest(approval) != row["approval_hash"] or verify(json.loads(raw), json.loads(approval)) is not True):
            raise Blocked("input or approval mismatch")
        spec = json.loads(raw)
        done, repairs = json.loads(row["done"]), json.loads(row["repairs"])
        pending = json.loads(row["pending"]) if row["pending"] else None
        planned = version in PLANNED
        agents = version == AGENT_VERSION
        recording = planned or version == PENDING_VERSION
        pipeline, attempt = PLANNED.get(version, (PENDING_STAGES if recording else STAGES, ("render", "evaluate")))
        staging = attempts
        if recording:
            if (not callable(verify_evidence) or set(stages) != pipeline.keys()
                    or not all(callable(stages[name]) for name in pipeline)):
                raise Blocked("missing or unexpected evidence adapter")
            order = list(pipeline)
            if planned:
                if not callable(repair):
                    raise Blocked("missing placement policy")
                archived = len(_history(done))
                if archived > min(2, repairs.get("render", 0), spec["limits"]["max_repairs_per_stage"],
                                  spec["limits"]["max_repairs_total"]):
                    raise Blocked("invalid archived repair count")
                order[3:3] = [f"{stage}-{i}" for i in range(archived) for stage in attempt]
                if archived and len(done) < len(order) - len(attempt):
                    raise Blocked("incomplete repair archive")
            else:
                repair = None
            if list(done) != order[:len(done)] or (pending and len(done) == len(order)):
                raise Blocked("invalid evidence checkpoint order")
            # Preserve the original in-flight rename location for jobs enqueued
            # before staging was split out. Never trust uncommitted debris.
            if _checked(base / "staging").exists():
                staging = base / "staging"
        limits = spec["limits"]
        history = _history(done)
        required = set(spec["acceptance_checks"])
        for decision in history:
            required.update(decision["blocking"])

        def verify_authority():
            if (_checked(base / "spec.json").read_bytes() != raw
                    or _checked(base / "approval.json").read_bytes() != approval
                    or verify(json.loads(raw), json.loads(approval)) is not True):
                raise Blocked("approval no longer valid")

        def verify_files():
            for item in done.values():
                self._validate(_checked(attempts / item["key"]), item["key"], item)
            verify_authority()
            checkpoint()

        def stage_key(stage, predecessors, prior):
            identity = [job, row["spec_hash"], row["approval_hash"], stage, version, predecessors]
            if prior and stage == "render":
                identity.append(prior)
            return _digest(_bytes(identity))

        def verify_attempt(folders, prior):
            seen = dict(history=[item["overrides"] for item in prior]) if agents else {}
            return verify_evidence(json.loads(raw), dict(folders), **seen) is True

        def correct(report, number, folders, manifests):
            policy = partial(repair, inputs=dict(folders)) if agents else repair
            return _correction(spec, report, required, policy, number, manifests, attempt)

        inputs = {}
        for stage, state in pipeline.items():
            checkpoint()
            upstream = {name: done[name]["manifest"] for name in inputs}
            if planned and stage == "render" and history:
                # Rebuild each archived attempt in the original key order. Never
                # accept an override merely because a row names a prior evaluation.
                verify_files()
                for i, previous in enumerate(history):
                    prior_inputs, manifests = dict(inputs), dict(upstream)
                    for step in attempt:
                        item = done[f"{step}-{i}"]
                        if item["key"] != stage_key(step, manifests, history[:i]):
                            raise Blocked("unbound prior attempt")
                        prior_inputs[step] = attempts / item["key"] / "artifacts"
                        manifests[step] = item["manifest"]
                    if not verify_attempt(prior_inputs, history[:i]):
                        raise Blocked("invalid prior evidence")
                    prior_report = json.loads((prior_inputs["evaluate"] / "evaluation.json").read_bytes())
                    expected = correct(prior_report, i+1, prior_inputs, manifests)
                    if expected is None or _bytes(previous) != _bytes(expected):
                        raise Blocked("changed placement decision")
            key = stage_key(stage, upstream, history)
            dest = _checked(attempts / key)
            if stage in done:
                self._validate(dest, key, done[stage])
            else:
                if pending is None and dest.exists():
                    raise Blocked("unclaimed stage output")
                if pending is not None and (
                        not isinstance(pending, dict) or set(pending) != {"key", "temp", "manifest"}
                        or pending["key"] != key or not isinstance(pending["temp"], str)
                        or not re.fullmatch(r"\.stage-[0-9a-f]{32}", pending["temp"])):
                    raise Blocked("invalid stage intent")
                with self._transaction() as db:
                    self._owned(db, job, token)
                    if recording and pending is None and row["state"] == state:
                        # The previous lease ended mid-callback. There is no durable
                        # output intent to recover. Charge before replaying work.
                        if not _can_spend(limits, repairs, stage):
                            raise Blocked("interrupted stage budget exhausted")
                        repairs[stage] = repairs.get(stage, 0) + 1
                        db.execute("UPDATE jobs SET repairs=? WHERE id=?", (json.dumps(repairs), job))
                        self._event(db, job, state, "retry")
                    else:
                        self._event(db, job, state, "recover" if pending else "start")
                if pending is None:
                    while True:
                        try:
                            callback = stages[stage]
                            if recording or (stage == "render" and (repair is not None or history)):
                                verify_files()
                            if stage == "render" and history:
                                callback = partial(callback, repair=deepcopy(history[-1]["overrides"]))
                            if agents and stage in ("critique", "choice"):
                                callback = partial(callback, history=[deepcopy(h["overrides"]) for h in history])
                            pending = self._produce(callback, raw, stage, staging, key, inputs, version)
                            break
                        except TransientError:
                            if not _can_spend(limits, repairs, stage):
                                raise Blocked("retry budget exhausted") from None
                            repairs[stage] = repairs.get(stage, 0) + 1
                            with self._transaction() as db:
                                self._owned(db, job, token)
                                db.execute("UPDATE jobs SET repairs=? WHERE id=?", (json.dumps(repairs), job))
                                self._event(db, job, state, "retry")
                    # A durable intent authenticates both sides of the rename window.
                    with self._transaction() as db:
                        self._owned(db, job, token)
                        db.execute("UPDATE jobs SET pending=? WHERE id=?", (json.dumps(pending), job))
                if recording:
                    verify_files()
                source = _checked(_checked(staging) / pending["temp"])
                if source.exists() == dest.exists():
                    raise Blocked("ambiguous stage recovery")
                self._validate(source if source.exists() else dest, key, pending)
                with self._transaction() as db:
                    self._owned(db, job, token)
                    if source.exists():
                        source.rename(dest)
                        _sync_dir(attempts)
                        if staging != attempts:
                            _sync_dir(staging)
                    # A rename can outlive authority or the lease. Keep the
                    # intent recoverable until the moved files can be published.
                    if recording:
                        verify_authority()
                        self._owned(db, job, token)
                    done[stage] = {"key": key, "manifest": pending["manifest"]}
                    db.execute("UPDATE jobs SET done=?,pending=NULL WHERE id=?", (json.dumps(done), job))
                    self._event(db, job, state, "checkpoint")
                pending = None
            inputs[stage] = dest / "artifacts"

        verify_files()
        if recording:
            # Verification also runs on resume after the final rename or commit.
            if not verify_attempt(inputs, history):
                raise Blocked("invalid pending evidence")
            verify_files()
            if not planned:
                with self._transaction() as db:
                    self._owned(db, job, token)
                    self._event(db, job, "BLOCKED", "independent checks incomplete or failed")
                return

        report = json.loads((inputs["evaluate"] / "evaluation.json").read_bytes())
        checks = _blocking_checks(report, required)
        accepted = bool(not recording and checks and report["accepted"] and all(v == "pass" for v in checks.values()))

        if repair is not None and _can_spend(limits, repairs, "render"):
            manifests = {name: item["manifest"] for name, item in done.items()}
            decision = correct(report, len(history)+1, inputs, manifests)
            if decision and all(item["overrides"] != decision["overrides"] for item in history):
                return self._schedule_repair(job, token, done, repairs, decision, attempt)

        with self._transaction() as db:
            self._owned(db, job, token)
            if not accepted:
                self._event(db, job, "BLOCKED", "independent checks incomplete or failed")
            else:
                self._event(db, job, "ACCEPTED", "independent checks passed")
                self._event(db, job, "PACKAGED", "immutable local bundle")

    def _schedule_repair(self, job, token, done, repairs, decision, attempt):
        """Roll over both checkpoints and charge once. Resume from the stored row on restart."""
        index = decision["round"] - 1
        planned = "evidence" in done
        for name in attempt:
            done[f"{name}-{index}"] = done.pop(name)
        done[f"evaluate-{index}"]["decision"] = decision
        repairs["render"] = repairs.get("render", 0) + 1
        with self._transaction() as db:
            self._owned(db, job, token)
            db.execute("UPDATE jobs SET done=?,repairs=? WHERE id=?",
                       (json.dumps(done), json.dumps(repairs), job))
            self._event(db, job, "REPAIRING" if planned else "RENDERING", "repair")
            return self._row(db, job)

    @staticmethod
    def _produce(callback, raw, stage, attempts, key, inputs, version):
        temp = attempts / (".stage-" + uuid4().hex)
        temp.mkdir()
        out = temp / "artifacts"
        out.mkdir()
        result = callback(json.loads(raw), dict(inputs), out)
        checkpoint()
        if stage == "evaluate":
            _write(out / "evaluation.json", _bytes(result))
        manifest = _bytes({"key": key, "stage": stage, "version": version, "spec_sha256": _digest(raw),
                           "files": _hashes(out, sync=True)})
        _write(temp / "manifest.json", manifest)
        _sync_dir(temp)
        _sync_dir(attempts)
        return {"key": key, "temp": temp.name, "manifest": _digest(manifest)}

    @staticmethod
    def _validate(folder, key, item):
        manifest = _checked(_checked(folder) / "manifest.json").read_bytes()
        if item["key"] != key or _digest(manifest) != item["manifest"]:
            raise Blocked("manifest mismatch")
        if _hashes(folder / "artifacts") != json.loads(manifest)["files"]:
            raise Blocked("artifact mismatch")
