"""Independent v0.3 evidence and review linkage for the offline S9 contract spike.

A successful return means the records are consistent. Rejections and requests for
repair are valid records too. This module cannot issue authorizations or change jobs.
"""
from datetime import datetime

from chart_chandler.contracts import digest, validate


# Preserve the hard gates independently of the producer and reject unknown IDs.
_DIMENSIONS = {
    "GEO-01": "geographic_integrity", "GEO-02": "geographic_integrity",
    "GEO-03": "geographic_integrity", "GEO-04": "geographic_integrity",
    "PRT-01": "cartographic_craft", "PRT-02": "cartographic_craft",
    "PRT-03": "cartographic_craft", "LBL-01": "cartographic_craft",
    "WEB-01": "communication_effectiveness", "VIS-01": "aesthetic_quality",
    "SRC-01": "cross_cutting", "DEL-01": "cross_cutting", "RUN-01": "cross_cutting",
}
_COMMON = {"GEO-01", "GEO-02", "GEO-04", "SRC-01", "DEL-01", "RUN-01", "VIS-01"}
_MEDIA = {"print": {"PRT-01", "PRT-02", "PRT-03"}, "web": {"WEB-01"}}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _ref(record):
    return {key: record[key] for key in ("type", "id", "version")} | {"sha256": digest(record)}


def _checks(spec, candidate, qa, approving):
    medium = spec["medium"]
    _require(medium in _MEDIA, "Unsupported review medium")
    required = set(spec["acceptance_checks"])
    mandatory = _COMMON | _MEDIA[medium]
    _require(mandatory <= required <= mandatory | {"GEO-03", "LBL-01"},
             "Incomplete or unsupported required check set")
    rows = qa["checks"]
    _require(len(rows) == len(required) and {row["id"] for row in rows} == required,
             "Missing, duplicate or unexpected checks")
    paths = {artifact["path"] for artifact in candidate["artifacts"]}
    for row in rows:
        key = row["id"]
        _require(row["dimension"] == _DIMENSIONS[key] and row["severity"] == "blocking",
                 f"Wrong dimension or downgraded check {key}")
        _require(row["evidence_ref"] in paths, f"Missing candidate evidence for {key}")
        _require(all(row[name].strip() for name in ("expected", "observed", "tolerance")),
                 f"Missing observation for {key}")
        if row["verdict"] == "pass":
            _require(row["observed"].strip().casefold() not in {"unknown", "unverified", "n/a", "tbd"},
                     f"Placeholder observation for {key}")
        if row["verdict"] == "not_applicable":
            _require((row["applicability_reason"] or "").strip(), f"Unexplained exclusion for {key}")
        # All declared checks are required for the approved scope in S9.
        _require(not approving or row["verdict"] == "pass", f"Unresolved required check {key}")


def check_review(spec, candidate, qa, review, *, trusted_qa_hash, trusted_review_hash):
    """Validate a recorded decision against independent, externally supplied pins.

    The caller validates MapSpec, candidate structure and actual artifact bytes.
    Only an evaluator record and a separately authorized human decision from
    trusted local storage may supply the two pins. Never derive pins from a
    submitted bundle. String fields alone cannot establish a person's identity.
    """
    validate("v0.3/qa-report", qa)
    validate("v0.3/review-decision", review)
    candidate_ref, qa_ref = _ref(candidate), _ref(qa)
    _require(qa_ref["sha256"] == trusted_qa_hash and digest(review) == trusted_review_hash,
             "Missing or changed independent report or human decision")
    chain = (candidate, qa, review)
    _require(len({r["id"] for r in chain}) == len(chain), "Duplicate evidence IDs")
    scope = digest(spec)
    _require(all(r["approved_spec_hash"] == scope for r in chain), "Changed approved scope")
    times = [datetime.strptime(r["created_at"], "%Y-%m-%dT%H:%M:%SZ") for r in chain]
    _require(times == sorted(times), "Evidence predates its input")
    _require(qa["candidate_hash"] == review["candidate_hash"] == candidate_ref["sha256"]
             and review["qa_hash"] == qa_ref["sha256"], "Stale candidate or report")
    _require(qa["upstream"] == [candidate_ref] and len(review["upstream"]) == 2
             and all(ref in review["upstream"] for ref in (candidate_ref, qa_ref)),
             "Invalid evidence linkage")
    _require(review["reviewer_role"] in {"owner", "delegated_human"}
             and review["reviewer"].strip() and all(s.strip() for s in review["reasons"]),
             "Missing accountable reviewer or reasons")
    _require(qa["evaluator_version"].strip() and not qa["human_review_refs"],
             "Require evaluator version and independent report before review")
    findings = {f["finding_id"] for f in qa["critiques"]}
    unresolved = review["unresolved_advisory_issues"]
    _require(len(findings) == len(qa["critiques"])
             and len(set(unresolved)) == len(unresolved) and set(unresolved) <= findings,
             "Duplicate or unknown advisory reference")
    _checks(spec, candidate, qa, review["decision"] == "approve")
