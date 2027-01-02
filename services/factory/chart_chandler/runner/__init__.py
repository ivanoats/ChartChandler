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
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from .. import migrations, workspace
from ..hashing import canonical, digest, digest_bytes
from .maintenance import enqueue_guard
from . import diagnostics
from .policies import (
    AGENT_ATTEMPT as AGENT_ATTEMPT,
    AGENT_STAGES as AGENT_STAGES,
    AGENT_VERSION as AGENT_VERSION,
    VISUAL_VERSION as VISUAL_VERSION,
    ATTEMPT as ATTEMPT,
    PENDING_STAGES as PENDING_STAGES,
    PENDING_VERSION as PENDING_VERSION,
    PLANNED as PLANNED,
    PLANNED_VERSION as PLANNED_VERSION,
    SALISH_REVIEW,
    SALISH_VERSION,
    STAGES as STAGES,
    Blocked,
    for_version,
)

TERMINAL = {"PACKAGED", "BLOCKED", "FAILED", "CANCELLED"}
_ACTIVE = ContextVar("current_worker", default=None)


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
    stage: str = "validation"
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


def _locked(error):
    return (isinstance(error, sqlite3.OperationalError)
            and getattr(error, "sqlite_errorcode", 0) & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED))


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


def _correction(spec, report, required, repair, number, manifests, records, *, visual=False):
    checks = _blocking_checks(report, required)
    if not checks or report["accepted"]:
        return None
    if visual and (set(checks) != required or len(checks) != len(report["checks"])):
        return None
    if "fail" not in checks.values() and not (
        visual and all(v == ("unverified" if k in {"RUN-01", "VIS-01"} else "pass") for k, v in checks.items())
    ):
        return None
    overrides = repair(spec, report, number)
    if overrides is None:
        return None
    if not isinstance(overrides, dict) or not overrides:
        raise Blocked("invalid repair")
    pins = {("evaluation" if k == "evaluate" else k) + "_manifest": manifests[k] for k in records}
    return dict(round=number, overrides=json.loads(canonical(overrides)), blocking=sorted(checks),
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
            if migrations.current(db, migrations.JOBS):
                return
        with self._transaction() as db:
            migrations.migrate(db, migrations.JOBS)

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
        if spec.get("medium") == "web":
            workspace.require_web_workspace()
        limits = spec["limits"]
        initial = "APPROVED"
        if version == SALISH_VERSION:
            from .. import salish
            if not salish.verify(spec, approval):
                raise Blocked("unregistered public proof")
            initial = "QUEUED"
        elif (not isinstance(approval, dict) or spec.get("synthetic") is not True
                or any(type(value) not in (int, float) or value != 0
                       for value in (limits.get("max_cost_usd"), approval.get("max_cost_usd")))):
            raise Blocked("only approved zero-cost synthetic runs")
        with enqueue_guard(self.runs):
            return self._enqueue(spec, approval, version, initial, limits)

    def _enqueue(self, spec, approval, version, initial, limits):
        job = uuid4().hex
        path = self.runs / job
        path.mkdir(mode=0o700)
        (path / "attempts").mkdir()
        if for_version(version).recording:
            (path / "staging").mkdir()
        spec_raw, approval_raw = canonical(spec), canonical(approval)
        _write(path / "spec.json", spec_raw)
        _write(path / "approval.json", approval_raw)
        _sync_dir(path)
        _sync_dir(self.runs)
        with self._transaction() as db:
            db.execute("""INSERT INTO jobs(id,state,spec_hash,approval_hash,version,deadline)
                          VALUES(?,?,?,?,?,?)""", (job, initial, digest_bytes(spec_raw), digest_bytes(approval_raw),
                                                  version, time.time() + min(1200, limits["max_runtime_seconds"])))
            self._event(db, job, initial, "queued")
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
        if digest_bytes(raw) != item["manifest"]:
            raise Blocked("manifest mismatch")
        expected = json.loads(raw)["files"][name]
        path = _checked(folder / "artifacts")
        for part in Path(name).parts:
            path = _checked(path / part)
        data = path.read_bytes()
        if digest_bytes(data) != expected:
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
            if row["state"] in ("FAILED", "BLOCKED"):
                last = db.execute("SELECT * FROM events WHERE job=? ORDER BY id DESC LIMIT 1", (job,)).fetchone()
                if last and (failure := diagnostics.event(last).get("failure")):
                    result["failure"] = failure
            if decisions := _history(done):
                result["decisions"] = decisions
            return result

    def events(self, job, after=0):
        with self._read() as db:
            self._row(db, job)
            rows = db.execute("SELECT * FROM events WHERE job=? AND id>? ORDER BY id", (job, after))
            return [diagnostics.event(r) for r in rows]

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

    def _installed_spec_hash(self, job):
        """Check workspace support before taking a lease or recording a resume."""
        with self._read() as db:
            row = self._row(db, job)
        if row["state"] in TERMINAL:
            return None
        if not isinstance(job, str) or not re.fullmatch(r"[0-9a-f]{32}", job):
            raise Blocked("invalid job id")
        base = _checked(_checked(self.runs) / job)
        path = _checked(base / "spec.json")
        if not path.is_file() or path.stat().st_nlink != 1:
            raise Blocked("unsupported job input")
        raw = path.read_bytes()
        if digest_bytes(raw) != row["spec_hash"]:
            raise Blocked("job input digest mismatch")
        if json.loads(raw).get("medium") == "web":
            workspace.require_web_workspace()
        return row["spec_hash"]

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
        if version == SALISH_VERSION:
            from .. import salish
            if (verify is not salish.verify or verify_evidence is not salish.verify_evidence
                    or stages != salish.stages() or repair is not None):
                raise Blocked("public proofs require the registered adapters")
        job, token = job_id, uuid4().hex
        installed = workspace.INSTALLED
        checked_hash = self._installed_spec_hash(job) if installed else None
        with self._transaction() as db:
            row = self._row(db, job)
            if row["state"] not in TERMINAL:
                if installed and row["spec_hash"] != checked_hash:
                    raise Blocked("job changed before claim")
                if row["lease"] and row["expires"] > time.time():
                    raise Busy("already claimed")
                if for_version(row["version"]).archives and row["lease"] and row["pending"] is None:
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
                    claim.stage = "validation"
                    row = self._work(row, token, stages, verify, version, repair, verify_evidence)
            except Busy:
                raise
            except Exception as error:
                if _locked(error):
                    # A busy database says nothing about the job. Leave it resumable.
                    raise Busy("database is locked") from error
                with self._read() as db:
                    self._owned(db, job, token, check_time=False)
                detail = diagnostics.record(self.runs, job, claim.stage, error)
                with self._transaction() as db:
                    self._owned(db, job, token, check_time=False)
                    state = "BLOCKED" if isinstance(error, (ValueError, PermissionError)) else "FAILED"
                    self._event(db, job, state, detail)
        except Busy:
            if self.status(job)["state"] != "CANCELLED":
                raise
        finally:
            _ACTIVE.reset(context)
            claim.stop.set()
            heartbeat.join()
        return self.status(job)

    def _work(self, row, token, stages, verify, version, repair, verify_evidence):
        return _Attempt(self, row, token, stages, verify, version, repair, verify_evidence).execute()

    def _schedule_repair(self, job, token, done, repairs, decision, policy):
        """Archive the attempt and charge once. Resume from the stored row on restart."""
        index = decision["round"] - 1
        for name in policy.attempt:
            done[f"{name}-{index}"] = done.pop(name)
        done[f"evaluate-{index}"]["decision"] = decision
        repairs["render"] = repairs.get("render", 0) + 1
        with self._transaction() as db:
            self._owned(db, job, token)
            db.execute("UPDATE jobs SET done=?,repairs=? WHERE id=?",
                       (json.dumps(done), json.dumps(repairs), job))
            self._event(db, job, "REPAIRING" if policy.archives else "RENDERING", "repair")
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
            _write(out / "evaluation.json", canonical(result))
        manifest = canonical({"key": key, "stage": stage, "version": version, "spec_sha256": digest_bytes(raw),
                              "files": _hashes(out, sync=True)})
        _write(temp / "manifest.json", manifest)
        _sync_dir(temp)
        _sync_dir(attempts)
        return {"key": key, "temp": temp.name, "manifest": digest_bytes(manifest)}

    @staticmethod
    def _validate(folder, key, item):
        manifest = _checked(_checked(folder) / "manifest.json").read_bytes()
        if item["key"] != key or digest_bytes(manifest) != item["manifest"]:
            raise Blocked("manifest mismatch")
        if _hashes(folder / "artifacts") != json.loads(manifest)["files"]:
            raise Blocked("artifact mismatch")


class _Attempt:
    """One pass over a durable job row. A repair always reloads from SQLite."""

    def __init__(self, worker, row, token, stages, verify, version, repair, verify_evidence):
        self.worker = worker
        self.row, self.token, self.job = row, token, row["id"]
        self.version, self.policy = version, for_version(version)
        self.stages, self.verify, self.verify_evidence = stages, verify, verify_evidence
        self.repair = repair if self.policy.allows_repair else None
        self.base = _checked(worker.runs / self.job)
        self.attempts = _checked(self.base / "attempts")
        self.raw = _checked(self.base / "spec.json").read_bytes()
        self.approval = _checked(self.base / "approval.json").read_bytes()
        if (row["version"] != version or digest_bytes(self.raw) != row["spec_hash"]
                or digest_bytes(self.approval) != row["approval_hash"]
                or verify(json.loads(self.raw), json.loads(self.approval)) is not True):
            raise Blocked("input or approval mismatch")
        self.spec = json.loads(self.raw)
        self.limits = self.spec["limits"]
        self.done, self.repairs = json.loads(row["done"]), json.loads(row["repairs"])
        self.pending = json.loads(row["pending"]) if row["pending"] else None
        self.policy.validate_adapters(stages, verify_evidence, self.repair)
        self.policy.validate_checkpoints(self.done, self.pending, self.repairs, self.limits)
        self.history = _history(self.done)
        # Older jobs have their in-flight rename inside attempts.
        self.staging = self.attempts
        if self.policy.recording and _checked(self.base / "staging").exists():
            self.staging = self.base / "staging"
        self.required = set(self.spec["acceptance_checks"])
        for decision in self.history:
            self.required.update(decision["blocking"])

    def execute(self):
        inputs, upstream = {}, {}
        claim = _ACTIVE.get()
        for stage, state in self.policy.pipeline.items():
            claim.stage = stage
            checkpoint()
            if self.policy.archives and stage == "render" and self.history:
                self._verify_archive(inputs, upstream)
                claim.stage = stage
            key = self._key(stage, upstream, self.history)
            dest = _checked(self.attempts / key)
            if stage in self.done:
                self.worker._validate(dest, key, self.done[stage])
            else:
                self._start(stage, state, key, dest)
                if self.pending is None:
                    self._produce(stage, state, key, inputs)
                self._publish(stage, state, key, dest)
            inputs[stage] = dest / "artifacts"
            upstream[stage] = self.done[stage]["manifest"]
        claim.stage = "verification"
        return self._finish(inputs)

    def _key(self, stage, predecessors, history):
        identity = [self.job, self.row["spec_hash"], self.row["approval_hash"], stage, self.version, predecessors]
        if history and stage == "render":
            identity.append(history)
        return digest(identity)

    def _verify_authority(self):
        if (_checked(self.base / "spec.json").read_bytes() != self.raw
                or _checked(self.base / "approval.json").read_bytes() != self.approval
                or self.verify(json.loads(self.raw), json.loads(self.approval)) is not True):
            raise Blocked("approval no longer valid")

    def _verify_files(self):
        for item in self.done.values():
            self.worker._validate(_checked(self.attempts / item["key"]), item["key"], item)
        self._verify_authority()
        checkpoint()

    def _correct(self, report, number, folders, manifests):
        claim = _ACTIVE.get()
        previous = claim.stage
        claim.stage = "repair"
        repair = self.policy.correction(self.repair, folders)
        result = _correction(self.spec, report, self.required, repair, number, manifests, self.policy.attempt,
                             visual=self.version == VISUAL_VERSION)
        # Preserve the repair stage only if correction itself raised.
        claim.stage = previous
        return result

    def _verify_archive(self, inputs, upstream):
        # Replay each archived attempt in key order before trusting an override.
        self._verify_files()
        for i, previous in enumerate(self.history):
            prior, manifests = dict(inputs), dict(upstream)
            for step in self.policy.attempt:
                item = self.done[f"{step}-{i}"]
                if item["key"] != self._key(step, manifests, self.history[:i]):
                    raise Blocked("unbound prior attempt")
                prior[step] = self.attempts / item["key"] / "artifacts"
                manifests[step] = item["manifest"]
            if not self.policy.verify(self.verify_evidence, json.loads(self.raw), prior, self.history[:i]):
                raise Blocked("invalid prior evidence")
            report = json.loads((prior["evaluate"] / "evaluation.json").read_bytes())
            expected = self._correct(report, i+1, prior, manifests)
            if expected is None or canonical(previous) != canonical(expected):
                raise Blocked("changed placement decision")

    def _retry(self, db, stage, state):
        if not _can_spend(self.limits, self.repairs, stage):
            raise Blocked("retry budget exhausted") from None
        self.repairs[stage] = self.repairs.get(stage, 0) + 1
        db.execute("UPDATE jobs SET repairs=? WHERE id=?", (json.dumps(self.repairs), self.job))
        self.worker._event(db, self.job, state, "retry")

    def _start(self, stage, state, key, dest):
        pending = self.pending
        if pending is None and dest.exists():
            raise Blocked("unclaimed stage output")
        if pending is not None and (
                not isinstance(pending, dict) or set(pending) != {"key", "temp", "manifest"}
                or pending["key"] != key or not isinstance(pending["temp"], str)
                or not re.fullmatch(r"\.stage-[0-9a-f]{32}", pending["temp"])):
            raise Blocked("invalid stage intent")
        with self.worker._transaction() as db:
            self.worker._owned(db, self.job, self.token)
            if self.policy.recording and pending is None and self.row["state"] == state:
                # Interrupted callback without a durable intent. Charge before replay.
                self._retry(db, stage, state)
            else:
                self.worker._event(db, self.job, state, "recover" if pending else "start")

    def _produce(self, stage, state, key, inputs):
        while True:
            try:
                callback = self.stages[stage]
                if self.policy.recording or (stage == "render" and (self.repair is not None or self.history)):
                    self._verify_files()
                callback = self.policy.callback(stage, callback, self.history)
                self.pending = self.worker._produce(callback, self.raw, stage, self.staging, key, inputs, self.version)
                break
            except TransientError:
                with self.worker._transaction() as db:
                    self.worker._owned(db, self.job, self.token)
                    self._retry(db, stage, state)
        # A durable intent authenticates both sides of the rename window.
        with self.worker._transaction() as db:
            self.worker._owned(db, self.job, self.token)
            db.execute("UPDATE jobs SET pending=? WHERE id=?", (json.dumps(self.pending), self.job))

    def _publish(self, stage, state, key, dest):
        if self.policy.recording:
            self._verify_files()
        source = _checked(_checked(self.staging) / self.pending["temp"])
        if source.exists() == dest.exists():
            raise Blocked("ambiguous stage recovery")
        self.worker._validate(source if source.exists() else dest, key, self.pending)
        with self.worker._transaction() as db:
            self.worker._owned(db, self.job, self.token)
            if source.exists():
                source.rename(dest)
                _sync_dir(self.attempts)
                if self.staging != self.attempts:
                    _sync_dir(self.staging)
            # A rename can outlive authority or the lease. Keep the intent
            # recoverable until the moved files can be published.
            if self.policy.recording:
                self._verify_authority()
                self.worker._owned(db, self.job, self.token)
            self.done[stage] = {"key": key, "manifest": self.pending["manifest"]}
            db.execute("UPDATE jobs SET done=?,pending=NULL WHERE id=?", (json.dumps(self.done), self.job))
            self.worker._event(db, self.job, state, "checkpoint")
        self.pending = None

    def _finish(self, inputs):
        self._verify_files()
        if self.policy.recording:
            # Recheck evidence even on resume after the final checkpoint.
            if not self.policy.verify(self.verify_evidence, json.loads(self.raw), inputs, self.history):
                if self.version == SALISH_VERSION:
                    return self._complete(False)
                raise Blocked("invalid pending evidence")
            self._verify_files()

            if not self.policy.allows_repair:
                return self._complete(False, evidence_verified=True)

        report = json.loads((inputs["evaluate"] / "evaluation.json").read_bytes())
        checks = _blocking_checks(report, self.required)
        accepted = bool(checks and report["accepted"] and all(v == "pass" for v in checks.values()))
        if self.repair is not None and _can_spend(self.limits, self.repairs, "render"):
            manifests = {name: item["manifest"] for name, item in self.done.items()}
            decision = self._correct(report, len(self.history)+1, inputs, manifests)
            if decision and all(item["overrides"] != decision["overrides"] for item in self.history):
                return self.worker._schedule_repair(self.job, self.token, self.done, self.repairs,
                                                    decision, self.policy)
        return self._complete(accepted)

    def _complete(self, accepted, *, evidence_verified=False):
        with self.worker._transaction() as db:
            self.worker._owned(db, self.job, self.token)
            if self.version == SALISH_VERSION:
                detail = SALISH_REVIEW if evidence_verified else "public proof failed independent checks"
                self.worker._event(db, self.job, "BLOCKED", detail)
            elif self.policy.recording or not accepted:
                self.worker._event(db, self.job, "BLOCKED", "independent checks incomplete or failed")
            else:
                self.worker._event(db, self.job, "ACCEPTED", "independent checks passed")
                self.worker._event(db, self.job, "PACKAGED", "immutable local bundle")
