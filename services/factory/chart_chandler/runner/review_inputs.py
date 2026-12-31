"""Read a complete planned job from the caller's consistent view of the jobs ledger."""
from functools import partial
import json
import re

from .. import agent_records, pending
from ..contracts import canonical, digest, digest_bytes
from ..data.atlas import is_planned
from . import AGENT_VERSION, VISUAL_VERSION, PLANNED, PLANNED_VERSION, Blocked, _can_spend, _checked, _correction


def _trace(db, job, order, limits, charges, version=PLANNED_VERSION):
    """Only a durable rename recovery proves interruption. Retry and repair are ambiguous."""
    events = [dict(row) for row in db.execute("SELECT * FROM events WHERE job=? ORDER BY id", (job,))]
    trace = iter((entry["state"], entry["detail"]) for entry in events if entry["detail"] != "resume")
    for index, event in enumerate(events):
        if event["detail"] == "resume" and (
                not index or events[index-1]["state"] != event["state"]
                or events[index-1]["detail"] not in {"queued", "checkpoint", "repair", "resume"}):
            raise Blocked("unexpected between-stage resume")
    stages, attempt = PLANNED[version]
    spent = {}
    recovered = False

    def expect(state, detail):
        if next(trace, None) != (state, detail):
            raise Blocked("unexpected review event sequence")

    def spend(stage):
        if not _can_spend(limits, spent, stage):
            raise Blocked("review repair budget exceeded")
        spent[stage] = spent.get(stage, 0) + 1

    expect("APPROVED", "queued")
    for name in order:
        stage, _, suffix = name.partition("-")
        state = stages[stage]
        expect(state, "start")
        event = next(trace, None)
        while event == (state, "retry"):
            spend(stage)
            event = next(trace, None)
        while event == (state, "recover"):
            recovered = True
            event = next(trace, None)
        if event != (state, "checkpoint"):
            raise Blocked("missing review checkpoint")
        if stage == attempt[-1] and suffix:
            expect("REPAIRING", "repair")
            spend("render")
    expect("BLOCKED", "independent checks incomplete or failed")
    if next(trace, None) is not None or canonical(spent) != canonical(charges):
        raise Blocked("review event ledger mismatch")
    # A pre-intent retry may be a crash or a transient failure. It cannot
    # establish either side of a clean/recovered pair on its own.
    if not recovered and any(event["detail"] in {"retry", "resume"} for event in events):
        recovered = None
    return recovered, digest(events)


def _read(path, expected):
    if not _checked(path).is_file() or path.stat().st_nlink != 1:
        raise Blocked("unsupported review file")
    raw = path.read_bytes()
    if digest_bytes(raw) != expected:
        raise Blocked("review input digest mismatch")
    value = json.loads(raw)
    if raw != canonical(value):
        raise Blocked("noncanonical review input")
    return value


def _authority(factory, base, row):
    spec = _read(base / "spec.json", row["spec_hash"])
    approval = _read(base / "approval.json", row["approval_hash"])
    agents = row["version"] in (AGENT_VERSION, VISUAL_VERSION)
    verify = factory.authority.verify_agents if agents else factory.authority.verify
    if not is_planned(spec) or not verify(spec, approval):
        raise Blocked("invalid planned spec or approval")
    if agents and (row["version"] == VISUAL_VERSION) != (approval["version"] == "agents-2"):
        raise Blocked("agent approval version differs from worker")
    # An approval for agents wraps the one that the map itself was drawn under.
    return (spec, approval["approval"], approval) if agents else (spec, approval, None)


def _ledger(db, row):
    events = [dict(e) for e in db.execute("SELECT * FROM events WHERE job=? ORDER BY id", (row["id"],))]
    return digest([dict(row), events])


def recheck_files(factory, db, current):
    """Recheck the ledger rows and external files after adjudication, under both registry locks."""
    job = current["binding"]["job_id"]
    row = factory.jobs._row(db, job)
    if _ledger(db, row) != current["ledger_sha256"]:
        raise Blocked("job changed during review")
    base = _checked(_checked(factory.jobs.runs) / job)
    attempts = _checked(base / "attempts")
    for item in json.loads(row["done"]).values():
        factory.jobs._validate(attempts / item["key"], item["key"], item)
    _authority(factory, base, row)


def checked_checkpoint(jobs, row, attempts, name, item, manifests, history=()):
    """Authenticate a checkpoint against its job, predecessors and archived bytes."""
    job, version = row["id"], row["version"]
    stage, _, suffix = name.partition("-")
    fields = {"key", "manifest"}
    if stage == "evaluate" and suffix:
        fields.add("decision")
    identity = [job, row["spec_hash"], row["approval_hash"], stage, version, manifests]
    if stage == "render" and history:
        identity.append(history)
    key = digest(identity)
    if set(item) != fields or item["key"] != key:
        raise Blocked("unbound review checkpoint")
    folder = _checked(attempts / key)
    manifest = _read(folder / "manifest.json", item["manifest"])
    if manifest != dict(key=key, stage=stage, version=version,
                        spec_sha256=row["spec_hash"], files=manifest["files"]):
        raise Blocked("invalid review manifest")
    jobs._validate(folder, key, item)
    manifests[stage] = item["manifest"]
    return folder / "artifacts"


def _verify(factory, job, db):
    from ..workflow import repair_labels

    if not isinstance(job, str) or not re.fullmatch("[0-9a-f]{32}", job):
        raise Blocked("invalid job id")
    row = factory.jobs._row(db, job)
    if (row["version"] not in PLANNED or row["state"] != "BLOCKED"
            or any(row[k] is not None for k in ("pending", "lease", "expires"))):
        raise Blocked("expected a completed planned review stop")
    base = _checked(_checked(factory.jobs.runs) / job)
    attempts = _checked(base / "attempts")
    spec, approval, grant = _authority(factory, base, row)
    version = row["version"]
    stages, attempt = PLANNED[version]
    done = json.loads(row["done"])
    charges = json.loads(row["repairs"])
    count = sum(name.startswith("evaluate-") for name in done)
    shared = [name for name in stages if name not in attempt]
    archived = [f"{name}-{i}" for i in range(count) for name in attempt]
    if count > 2 or list(done) != [*shared, *archived, *attempt]:
        raise Blocked("unexpected review checkpoint order")
    recovery, events_sha256 = _trace(db, job, done, spec["limits"], charges, version)
    _, verify = pending.adapters(job, dict(approval=approval, hash=digest(approval)), {})
    history = []
    visual_attempts = []
    identities = {}
    required = set(spec["acceptance_checks"])

    def checkpoint(name, manifests):
        return checked_checkpoint(factory.jobs, row, attempts, name, done[name], manifests, history)

    common = {}
    upstream = {name: checkpoint(name, common) for name in shared}
    for index in range(count + 1):
        suffix = f"-{index}" if index < count else ""
        inputs, manifests = dict(upstream), dict(common)
        for stage in attempt:
            inputs[stage] = checkpoint(stage + suffix, manifests)
        if verify(spec, inputs) is not True:
            raise Blocked("invalid review evidence")
        policy = repair_labels
        if grant:
            agent_records.check(spec, grant, inputs, [item["overrides"] for item in history], identities=identities)
            policy = partial(agent_records.repair, inputs=dict(inputs))
        placement = history[-1]["overrides"]["placement"] if history else "preferred"
        if json.loads((inputs["render"] / "run.json").read_bytes())["versions"]["placement"] != placement:
            raise Blocked("unbound placement")
        original = json.loads((inputs["evaluate"] / "evaluation.json").read_bytes())
        if version == VISUAL_VERSION:
            visual_attempts.append((inputs, original))
        expected = _correction(spec, original, required, policy, index + 1, manifests, attempt,
                               visual=version == VISUAL_VERSION)
        if suffix:
            if not expected or canonical(done["evaluate" + suffix]["decision"]) != canonical(expected):
                raise Blocked("invalid archived repair")
            history.append(expected)
            required.update(expected["blocking"])
        elif expected and _can_spend(spec["limits"], charges, "render"):
            raise Blocked("unfinished placement repair")

    extra = {}
    if visual_attempts:
        best = agent_records.select(spec, visual_attempts)
        extra = dict(best_attempt=best, visual_attempts=visual_attempts)
        if best is None:
            # Retain diagnostic evidence without binding the last failed attempt to a reviewer.
            return dict(spec=spec, inputs=None, binding=None, **extra)
        inputs, original = visual_attempts[best]
    candidate = json.loads((inputs["candidate"] / "candidate-manifest.json").read_bytes())
    qa = json.loads((inputs["evidence"] / "qa-report.json").read_bytes())
    binding = dict(job_id=job, medium=spec["medium"], spec_sha256=row["spec_hash"],
                   approval_sha256=digest(approval), attempt_id=candidate["attempt_id"],
                   candidate_sha256=digest(candidate), qa_sha256=digest(qa),
                   artifacts={a["path"]: a["sha256"] for a in candidate["artifacts"]})
    return dict(spec=spec, approval=approval, candidate=candidate, qa=qa, original=original,
                inputs=inputs, binding=binding, recovery=recovery, events_sha256=events_sha256,
                ledger_sha256=_ledger(db, row), **extra)


def verified_attempts(factory, job: str, db) -> dict:
    """Recheck persisted approval, every attempt and the exact review stop. Never advance the job."""
    try:
        return _verify(factory, job, db)
    except (OSError, KeyError, IndexError, TypeError, AttributeError, RecursionError) as error:
        raise Blocked("invalid review inputs") from error


def verified(factory, job: str, db) -> dict:
    """Only expose a candidate to human review and scoring when the worker selected one."""
    current = verified_attempts(factory, job, db)
    if current["binding"] is None:
        raise Blocked("No visual attempt passed independent checks")
    return current
