"""Local owner decisions on immutable planned atlas checkpoints.

Only the operator CLI crosses the human-confirmation boundary. Offline packets
are untrusted copies. The job ledger holds the decision and its evidence pins.
"""
from contextlib import ExitStack
import ctypes
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import pwd
import stat
import sys
from tempfile import TemporaryDirectory

from .contracts import canonical, digest
from .evaluate.human import adjudicate, eligible
from .intake.bridge import drafts
from .intake.request import read_requirements
from .review_form import html
from .runner import _checked, _hashes
from .runner.maintenance import directory_fd
from .runner.review_inputs import recheck_files, verified

DIMENSIONS = ("geographic_integrity", "cartographic_craft", "aesthetic_quality", "communication_effectiveness")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _identity():
    # Same single-user, trusted local operator boundary as the approval CLI.
    uid = os.getuid()
    return f"{pwd.getpwuid(uid).pw_name} (uid {uid})"


def read_json(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        _require(stat.S_ISREG(os.fstat(fd).st_mode), "Expected a regular file")
        data = read_requirements(stream.read(65537))
    _require(isinstance(data, dict), "Expected a JSON object")
    return data


def _template(current, repeat):
    return dict(version="human-review-1", binding=current["binding"], repeat=repeat["binding"] if repeat else None,
                decision="", reason="", revision="", dimensions=dict.fromkeys(DIMENSIONS, ""))


def _pair(factory, db, job, repeat):
    current = verified(factory, job, db)
    if repeat is None:
        return current, None
    _require(isinstance(repeat, str) and repeat != job, "Expected a different repeat job")
    other = verified(factory, repeat, db)
    _require(current["binding"]["spec_sha256"] == other["binding"]["spec_sha256"],
             "Repeat job has a different approved specification")
    return current, other


def _packet(current, repeat, revision):
    template = _template(current, repeat)
    can_approve = eligible(current, repeat)
    records = {"template.json": template, "spec.json": current["spec"],
               "candidate-manifest.json": current["candidate"], "qa-report.json": current["qa"]}
    records["history.json"] = {
        item["binding"]["job_id"]: dict(events_sha256=item["events_sha256"], recovery=item["recovery"])
        for item in (current, repeat) if item
    }
    if revision:
        records["revision.json"] = revision
    if repeat:
        records["repeat-qa.json"] = repeat["qa"]
        records["repeat-candidate.json"] = repeat["candidate"]
    files = {name: canonical(item) + b"\n" for name, item in records.items()}
    files["review.html"] = html(template, current["spec"], current["qa"], can_approve, revision=revision).encode()
    return files, can_approve


def _expected(current, files):
    artifact_files = {"artifacts/" + k: v for k, v in current["binding"]["artifacts"].items()}
    return artifact_files | {k: hashlib.sha256(data).hexdigest() for k, data in files.items()}


def _saved(db, job):
    row = db.execute("SELECT payload, sha256, candidate FROM owner_reviews WHERE job=?", (job,)).fetchone()
    if not row:
        return None
    record = json.loads(row["payload"])
    binding = record["form"]["binding"]
    _require(canonical(record) == row["payload"] and digest(record) == row["sha256"]
             and binding["job_id"] == job and binding["candidate_sha256"] == row["candidate"],
             "Review history changed")
    return record


def _lineage(factory, db, current):
    link = factory.store.revision(current["approval"]["draft_id"])
    if link:
        parent = _saved(db, link["parent_job"])
        _require(parent and parent["form"]["decision"] == "repair"
                 and digest(parent) == link["receipt_sha256"]
                 and parent["form"]["revision"] == link["request"]
                 and link["spec_sha256"] == digest(current["spec"]), "Invalid revision history")
    return link


def _publish(parent_fd, source, destination):
    """Publish within the checked directory. Even an empty destination is protected."""
    if any(b"\0" in os.fsencode(name) for name in (source, destination)):
        raise ValueError("Embedded NUL in review export name")
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        operation, flag = libc.renameatx_np, 4  # RENAME_EXCL
    elif sys.platform == "linux" and hasattr(libc, "renameat2"):
        operation, flag = libc.renameat2, 1  # RENAME_NOREPLACE
    else:
        raise RuntimeError("Atomic review export requires renameatx_np or renameat2")
    operation.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    operation.restype = ctypes.c_int
    if operation(parent_fd, os.fsencode(source), parent_fd, os.fsencode(destination), flag):
        error = ctypes.get_errno()
        if error in (errno.ENOSYS, errno.ENOTSUP, errno.EINVAL):
            raise RuntimeError("Choose a filesystem with exclusive rename support")
        raise OSError(error, os.strerror(error))


def prepare(factory, job, directory, *, repeat=None):
    """Create an unsigned packet. Never write into a candidate or replace an export."""
    directory = Path(directory)
    with ExitStack() as stack, factory.jobs.snapshot() as db:
        _require(not _saved(db, job), "This candidate has a decision. Use review-status for its receipt.")
        current, other = _pair(factory, db, job, repeat)
        revision = _lineage(factory, db, current)
        files, can_approve = _packet(current, other, revision)
        _require(not os.path.lexists(directory), "Choose a new export directory")
        # Check physical ancestors too, including case aliases on macOS.
        root = factory.jobs.runs
        parent = directory.parent.resolve(strict=True)
        parent_fd = stack.enter_context(directory_fd(parent))
        for ancestor in (parent, *parent.parents):
            if ancestor.parent.samefile(root):
                if db.execute("SELECT 1 FROM jobs WHERE id=?", (ancestor.name.lower(),)).fetchone():
                    raise ValueError("Export outside all job directories")
                break
        with TemporaryDirectory(dir=parent, prefix=".review-") as temporary:
            staging = Path(temporary)
            target = staging / "artifacts"
            target.mkdir()
            for name in current["binding"]["artifacts"]:
                with (target / name).open("xb") as out:
                    out.write((current["inputs"]["render"] / name).read_bytes())
            for name, data in files.items():
                with (staging / name).open("xb") as out:
                    out.write(data)
            _require(_hashes(staging) == _expected(current, files), "Review export changed")
            _require(os.path.samestat(parent.stat(), os.fstat(parent_fd)), "Export parent changed")
            # In the jobs rollback journal this SELECT holds a shared lock
            # until after publication. A competing decision cannot commit.
            with factory.jobs._read() as live:
                _require(not _saved(live, job), "This candidate received a decision during export")
                _publish(parent_fd, staging.name, directory.name)
    return dict(job=job, file=str(directory/"review.html"), can_approve=can_approve,
                binding=current["binding"], repeat=repeat, revision=revision)


def _receipt(current, other, form, reviewer, stamp, revision):
    checked = adjudicate(current, other, form, reviewer=reviewer, stamp=stamp)
    return dict(version="owner-receipt-1", form=form, review=checked["review"], qa=checked["qa"],
                sources_sha256=digest(current["spec"]["sources"]), revision=revision,
                events_sha256=current["events_sha256"],
                repeat_events_sha256=other["events_sha256"] if other else None)


def _open(factory, db, job, form):
    repeat = form.get("repeat")
    if repeat is not None:
        _require(isinstance(repeat, dict) and isinstance(repeat.get("job_id"), str), "Invalid repeat reference")
    current, other = _pair(factory, db, job, repeat["job_id"] if repeat else None)
    template = _template(current, other)
    for key in ("version", "binding", "repeat"):
        _require(key in form and canonical(form[key]) == canonical(template[key]), f"Stale review {key}")
    return current, other, _lineage(factory, db, current)


def _replay(record, current, other, revision):
    decision = record["review"]
    expected = _receipt(current, other, record["form"], decision["reviewer"], decision["created_at"], revision)
    _require(canonical(expected) == canonical(record), "Stored decision no longer matches evidence")
    return record


def record(factory, job, directory, decision_file, *, confirm_owner_review):
    """Commit once, with an identical retry returning the original receipt."""
    _require(confirm_owner_review is True, "The local owner must explicitly confirm this decision")
    reviewer = _identity()
    form = read_json(decision_file)
    # Assess a ledger copy so that a slow review never blocks a worker.
    with factory.jobs.snapshot() as db:
        current, other, revision = _open(factory, db, job, form)
        existing = _saved(db, job)
    if not existing:
        files, _ = _packet(current, other, revision)
        directory = _checked(Path(directory))
        _require(_hashes(directory) == _expected(current, files), "Review packet differs from the live candidate")
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        receipt = _receipt(current, other, form, reviewer, stamp, revision)
        # Acquire jobs first, as on worker commits. Hold the late draft lock
        # through the jobs commit so authority cannot change during that write.
        with ExitStack() as locks, factory.jobs._transaction() as db:
            existing = _saved(db, job)
            if not existing:
                registry = locks.enter_context(factory.store.connect())
                registry.execute("BEGIN IMMEDIATE")
                recheck_files(factory, db, current)
                if other:
                    recheck_files(factory, db, other)
                _require(_lineage(factory, db, current) == revision, "Revision history changed")
                db.execute("INSERT INTO owner_reviews(job, candidate, payload, sha256) VALUES(?,?,?,?)",
                           (job, current["binding"]["candidate_sha256"], canonical(receipt), digest(receipt)))
    if existing:
        _require(existing["review"]["reviewer"] == reviewer and canonical(existing["form"]) == canonical(form),
                 "A different owner decision is already recorded for this candidate")
        receipt = _replay(existing, current, other, revision)
    return _result(receipt)


def _result(receipt):
    outcome = receipt["review"]["decision"]
    return dict(state={"repair": "REVISION_REQUESTED", "approve": "REVIEW_APPROVED", "reject": "REJECTED"}[outcome],
                receipt_sha256=digest(receipt), receipt=receipt)


def _review_status(factory, job):
    """Revalidate stored decisions before returning them, even after a successful commit."""
    with factory.jobs.snapshot() as db:
        receipt = _saved(db, job)
        if not receipt:
            current = verified(factory, job, db)
            return dict(state="AWAITING_REVIEW", job=job, binding=current["binding"],
                        revision=_lineage(factory, db, current)), current["spec"]["version"]
        current, other, revision = _open(factory, db, job, receipt["form"])
        result = _result(_replay(receipt, current, other, revision))
        if receipt["review"]["decision"] == "repair":
            link = factory.store.successor(job)
            if link:
                _require(link["request"] == receipt["form"]["revision"]
                         and link["receipt_sha256"] == result["receipt_sha256"], "Revision request changed")
            result["successor"] = link
        return result, current["spec"]["version"]


def status(factory, job):
    return _review_status(factory, job)[0]


def revise(factory, job, proposal, *, receipt_sha256, response):
    """Register a changed sibling draft. Never interpret review text as worker instructions."""
    reviewed, version = _review_status(factory, job)
    _require(reviewed["state"] == "REVISION_REQUESTED" and reviewed["receipt_sha256"] == receipt_sha256,
             "Expected the current revision request and receipt hash")
    _require(isinstance(response, str) and response.strip() and len(response) <= 1024, "Explain the changes")
    form = reviewed["receipt"]["form"]
    matches = [spec for spec in drafts(proposal, version=version) if spec["medium"] == form["binding"]["medium"]]
    _require(len(matches) == 1, "Revision must preserve the requested medium")
    spec = matches[0]
    _require(digest(spec) != form["binding"]["spec_sha256"], "Revision requires a changed draft")
    _require(digest(spec["sources"]) == reviewed["receipt"]["sources_sha256"],
             "Revision must preserve the source")
    link = dict(parent_job=job, receipt_sha256=receipt_sha256, request=form["revision"],
                response=response, spec_sha256=digest(spec))
    return factory.store.create(spec, revision=link)
