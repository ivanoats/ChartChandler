"""Independent, read-only review of verified final planned atlas candidates.

The journal supplies verified stage paths, recovery traces and owner identity.
The form can reference that evidence but cannot supply it or authorize release.
"""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json

from ..contracts import digest, validate
from . import local
from .pending import pending_report
from .planned import binding
from .s9 import _ref, _require, check_review

_DIMENSIONS = {"geographic_integrity", "cartographic_craft", "aesthetic_quality", "communication_effectiveness"}
_PLACEHOLDERS = {"unknown", "unverified", "n/a", "tbd", "pending", "todo", "none", "ok"}
_FORM = {"version", "binding", "repeat", "decision", "reason", "dimensions", "revision"}


def _note(value):
    _require(isinstance(value, str) and 1 <= len(value) <= 1024 and any(c.isalnum() for c in value)
             and value.strip().casefold() not in _PLACEHOLDERS, "Missing or placeholder review observation")


def _form(form, current, repeat):
    _require(isinstance(form, dict) and set(form) == _FORM and form["version"] == "human-review-1"
             and form["decision"] in ("approve", "repair", "reject"), "Invalid review form")
    _require(form["binding"] == current["binding"]
             and form["repeat"] == (None if repeat is None else repeat["binding"]), "Stale review binding")
    notes = form["dimensions"]
    _require(isinstance(notes, dict) and set(notes) == _DIMENSIONS, "Require all four review dimensions")
    for note in [form["reason"], *notes.values()]:
        _note(note)
    if form["decision"] == "repair":
        _note(form["revision"])
    else:
        _require(form["revision"] == "", "Only repair decisions can request a revision")


def _evidence(job, when):
    spec, candidate, qa = job["spec"], job["candidate"], job["qa"]
    approval = validate("approval", job["approval"])
    _require(spec["status"] == "draft" and spec["id"].startswith("planned-")
             and approval["spec_sha256"] == digest(spec), "Require approved planned MapSpec")
    projected = pending_report(spec, candidate, job["original"], created_at=qa["created_at"])
    _require(digest(projected) == digest(qa), "Changed pending QA")
    _require(datetime.fromisoformat(approval["approved_at"]) <= datetime.fromisoformat(candidate["created_at"])
             and datetime.fromisoformat(qa["created_at"]) <= when, "Review evidence out of order")
    files = {a["path"]: a["sha256"] for a in candidate["artifacts"]}
    _require(job["binding"] == dict(job_id=candidate["run_id"], medium=spec["medium"], spec_sha256=digest(spec),
             approval_sha256=digest(approval), attempt_id=candidate["attempt_id"], candidate_sha256=digest(candidate),
             qa_sha256=digest(qa), artifacts=files), "Evidence differs from verified job binding")
    raw = local(job["inputs"]["render"], "run.json").read_bytes()
    _require(sha256(raw).hexdigest() == files.pop("run.json"), "Changed run manifest")
    run = validate("run-manifest", json.loads(raw))
    _require(run["sha256"] == files and run["spec_sha256"] == digest(spec)
             and run["approval_sha256"] == digest(approval) and run["source_sha256"] == approval["source_sha256"]
             and candidate["tools"] == [dict(id=k, revision=v) for k, v in sorted(run["versions"].items())],
             "Candidate differs from verified run")
    return run


def _approval(current, repeat, first, second):
    _require(repeat is not None, "Approval requires a verified repeat job")
    a, b = current["candidate"], repeat["candidate"]
    _require(all(a[key] != b[key] for key in ("run_id", "attempt_id", "id")), "Cannot repeat the same candidate")
    _require(type(current["recovery"]) is bool and type(repeat["recovery"]) is bool
             and current["recovery"] != repeat["recovery"], "Require one clean and one recovered job")
    _require(all(a[key] == b[key] for key in ("adapter", "tools", "fonts", "exploration_seed", "render_seed"))
             and all(first[key] == second[key] for key in ("spec_sha256", "source_sha256", "design_sha256", "versions")),
             "Changed repeat scope or configuration")
    products = {"data.geojson", "atlas.json"}
    if a["medium"] == "print":
        products.add("atlas.pdf")
        products.update(f"page-{i:02}.png" for i in range(1, binding(current["spec"])["page_count"] + 1))
    else:
        products.add("index.html")
    _require(products <= first["sha256"].keys() and first["sha256"] == second["sha256"],
             "Missing or changed repeat products")
    for job in (current, repeat):
        for row in job["qa"]["checks"]:
            expected = "unverified" if row["id"] in {"RUN-01", "VIS-01"} else "pass"
            _require(row["verdict"] == expected, f'Unresolved or invalid gate {row["id"]}')


def eligible(current: dict, repeat: dict | None) -> bool:
    """Offer approval only if the pair already satisfies every nonvisual gate."""
    if repeat is None:
        return False
    try:
        now = datetime.now(timezone.utc)
        _approval(current, repeat, _evidence(current, now), _evidence(repeat, now))
    except (ValueError, OSError, KeyError, IndexError, TypeError):
        return False
    return True


def adjudicate(current: dict, repeat: dict | None, form: dict, *, reviewer: str, stamp: str) -> dict:
    """Derive deterministic benchmark records without modifying pending evidence."""
    _form(form, current, repeat)
    _require(isinstance(reviewer, str) and reviewer.strip() and not reviewer.upper().startswith("TEST DOUBLE"),
             "Require an accountable human owner")
    _require(isinstance(stamp, str) and stamp.endswith("Z"), "Require UTC decision time")
    when = datetime.fromisoformat(stamp)
    _require(when <= datetime.now(timezone.utc), "Future decision time")
    first = _evidence(current, when)
    second = _evidence(repeat, when) if repeat is not None else None
    spec, candidate = current["spec"], current["candidate"]
    qa = deepcopy(current["qa"])
    identity = digest([form, reviewer])
    if form["decision"] == "approve":
        _approval(current, repeat, first, second)
        # S9 keeps pre-decision QA acyclic. Link to the observations and
        # original reports by digest, then link the decision to this supplement.
        qa.update(id="assessed-" + identity, created_at=stamp, evaluator_version="planned-owner-supplement-v1")
        for row in qa["checks"]:
            if row["id"] == "VIS-01":
                row.update(verdict="pass", evidence_ref="atlas.pdf" if spec["medium"] == "print" else "index.html",
                           observed=f"Owner assessed all four dimensions. Review form SHA-256 {digest(form)}. "
                                    f"Pending QA SHA-256 {digest(current['qa'])}.")
            if row["id"] == "RUN-01":
                recovered = current if current["recovery"] else repeat
                row.update(verdict="pass", evidence_ref="run.json",
                           observed=f"All {len(first['sha256'])} products byte-identical with pinned inputs. "
                                    f"Recovered job {recovered['binding']['job_id']}. "
                                    f"Repeat binding SHA-256 {digest(repeat['binding'])}. "
                                    f"Repeat QA SHA-256 {digest(repeat['qa'])}.")
    reasons = [form["reason"]]
    if form["decision"] == "repair" and form["revision"] != reasons[0]:
        reasons.append(form["revision"])
    review = dict(type="review-decision", version="0.3", id="review-" + identity, created_at=stamp,
                  approved_spec_hash=digest(spec), upstream=[_ref(candidate), _ref(qa)],
                  candidate_hash=digest(candidate), qa_hash=digest(qa), reviewer=reviewer,
                  reviewer_role="owner", scope="benchmark", decision=form["decision"], reasons=reasons,
                  unresolved_advisory_issues=[])
    check_review(spec, candidate, qa, review, trusted_qa_hash=digest(qa), trusted_review_hash=digest(review))
    return dict(review=review, qa=qa)
