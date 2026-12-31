"""Preserve the original benchmark's per-job observations when projecting to S9."""
from datetime import datetime

from chart_chandler.contracts import digest, validate
from chart_chandler.evaluate.s9 import _checks, _DIMENSIONS, _ref, _require


def pending_report(spec, candidate, original, *, created_at):
    """Read-only conversion after caller verifies the original benchmark, job and files.

    The paired comparison cannot upgrade a single-job verdict. The run manifest
    anchors evidence outside the candidate (e.g. the browser and source fixture).
    No operator review, candidate approval or stage transition is created here.
    """
    validate("mapspec", spec)
    from .atlas import trial
    adapter = "reportlab" if spec["medium"] == "print" else "svg"
    if spec["id"].startswith("planned-"):
        from .planned import binding
        brief = binding(spec)
        adapter = brief["answers"].get("pipeline", adapter)
    else:
        brief = trial(spec)
    validate("v0.3-atlas/candidate-manifest" if brief else "v0.3/candidate-manifest", candidate)
    if brief:
        _require(candidate["adapter"] == adapter, "Wrong atlas adapter")
        if isinstance(brief, dict):
            from .print_stages import check_versions
            tools = {t["id"]: t["revision"] for t in candidate["tools"]}
            _require(len(tools) == len(candidate["tools"]), "Repeated tool identity")
            check_versions(brief["answers"], tools)
    validate("qa-report", original)
    _require(spec["synthetic"] and (brief or spec["title"] == "Meridian Reach") and
             spec["medium"] == candidate["medium"] and digest(spec) == candidate["approved_spec_hash"],
             "Wrong benchmark or stale candidate scope")
    paths = {a["path"] for a in candidate["artifacts"]}
    _require(len(paths) == len(candidate["artifacts"]) and "run.json" in paths,
             "Missing or ambiguous benchmark evidence")
    pending = {"VIS-01", "RUN-01"}
    if not brief and spec["medium"] == "web":
        pending.add("GEO-03")
    required = set(spec["acceptance_checks"])
    if brief:
        _require("LBL-01" in required and "GEO-03" not in required, "Missing or incorrect atlas checks")
    else:
        _require("GEO-03" in required, "Missing seam comparison")
    _require(not original["accepted"] and
             len(original["checks"]) == len(required) and {c["id"] for c in original["checks"]} == required,
             "Unexpected acceptance or incomplete individual evidence")
    checks = []
    for row in original["checks"]:
        key = row["id"]
        _require(key in _DIMENSIONS and row["severity"] == "blocking" and row["evidence"].strip()
                 and row["verdict"] != "not_applicable", "Unknown or downgraded required observation")
        _require(key not in pending or row["verdict"] != "pass", "Premature individual pass")
        checks.append(dict(id=key, dimension=_DIMENSIONS[key], severity=row["severity"],
                           expected=row["expected"], observed=row["observation"], tolerance=row["tolerance"],
                           evidence_ref=row["evidence"] if row["evidence"] in paths else "run.json",
                           verdict=row["verdict"], applicability_reason=None))
    ref = _ref(candidate)
    report = validate("v0.3/qa-report", dict(
        type="qa-report", version="0.3", id="pending-" + digest([ref, digest(original), created_at]),
        created_at=created_at, approved_spec_hash=digest(spec), upstream=[ref],
        candidate_hash=ref["sha256"], evaluator_version="atlas-v0.1-to-s9-v1" if brief else "meridian-v0.1-to-s9-v1",
        checks=checks, critiques=[], human_review_refs=[]))
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    _require(datetime.strptime(created_at, fmt) >= datetime.strptime(candidate["created_at"], fmt)
             and candidate["id"] != report["id"], "Invalid report date or identity")
    _checks(spec, candidate, report, approving=False)
    return report
