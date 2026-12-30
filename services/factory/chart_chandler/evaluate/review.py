"""Trusted local owner review of one synthetic benchmark pair.

Only the operator CLI supplies a review. No candidate file, role string or
benchmark test approval establishes the identity of a remote requester.
"""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3

from .benchmark import _canonical, _ledger, _require, _verified, compare_benchmarks


DIMENSIONS = (
    "visual_hierarchy", "figure_ground", "legibility_and_label_placement",
    "selection_and_generalization", "symbols_and_legend", "typography_composition_marginalia",
    "terrain_contrast", "edge_matching", "accessibility_and_audience_fit",
)
EVIDENCE = ("actual_size", "grayscale", "color_vision", "web_viewports", "keyboard", "editable_gis")


def _binding(print_dir, web_dir):
    """Read the committed render checkpoints, never paths supplied in a review."""
    jobs = []
    latest = 0
    for medium, directory in [("print", Path(print_dir)), ("web", Path(web_dir))]:
        rows, stamp = _ledger(directory)
        latest = max(latest, stamp)
        for row in rows:
            _, _, _, binding = _verified(directory, row, medium)
            jobs.append(binding)
    _require(len({"pending" in job for job in jobs}) == 1, "Mixed benchmark versions")
    _require(len({job["id"] for job in jobs}) == 4, "Four distinct job IDs required")
    return jobs, datetime.fromtimestamp(latest, timezone.utc)


def _eligible(report):
    checks = report["checks"]
    expected = {"RUN-01": "pass", "GEO-02": "pass", "GEO-03": "pass", "VIS-01": "unverified"}
    return (report["version"] == "0.1" and report["accepted"] is False
            and len(checks) == len(expected)
            and {c["id"]: c["verdict"] for c in checks if c["severity"] == "blocking"} == expected)


def _blank(jobs, report):
    return dict(version="0.1", jobs=jobs, benchmark_sha256=_canonical(report),
                reviewer="", reviewed_at="", owner_decision="",
                evidence={key: "" for key in EVIDENCE},
                dimensions={key: dict(score=None, notes="", remedy="") for key in DIMENSIONS})


def template_with_report(print_dir: Path, web_dir: Path) -> tuple[dict, dict]:
    """Return the unsigned form and its exact supporting report from one fresh comparison."""
    before = _binding(print_dir, web_dir)
    report = compare_benchmarks(print_dir, web_dir)
    _require(_eligible(report), "Automated benchmark evidence is incomplete or failed")
    _require(before == _binding(print_dir, web_dir), "Benchmark changed during comparison")
    return _blank(before[0], report), report


def template(print_dir: Path, web_dir: Path) -> dict:
    """Prepare an unsigned, unscored form only when the automated pair checks pass."""
    return template_with_report(print_dir, web_dir)[0]


def _note(value, name):
    _require(isinstance(value, str) and value.strip() and any(c.isalnum() for c in value),
             f"Missing {name}")
    _require(value.strip().casefold() not in {"n/a", "na", "tbd", "todo", "none", "unknown"},
             f"Provide a specific {name}")


def _score(review, blank, latest):
    _require(not any("pending" in job for job in blank["jobs"]),
             "The pending worker benchmark is diagnostic only. Legacy scoring cannot authorize it.")
    _require(isinstance(review, dict) and review.keys() == blank.keys(), "Unexpected review fields")
    for key in ("version", "jobs", "benchmark_sha256"):
        _require(review[key] == blank[key], f"Stale or altered {key}")
    _require(review["owner_decision"] == "approve", "Owner did not approve")
    _note(review["reviewer"], "reviewer identity")
    stamp = review["reviewed_at"]
    _require(isinstance(stamp, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)", stamp),
        "Enter an RFC 3339 review time with a timezone")
    when = datetime.fromisoformat(stamp)
    _require(latest <= when <= datetime.now(timezone.utc), "Review predates the jobs or is in the future")
    for field in ("dimensions", "evidence"):
        _require(isinstance(review[field], dict) and review[field].keys() == blank[field].keys(),
                 f"Incomplete or unexpected {field}")
    for key, note in review["evidence"].items():
        _note(note, f"{key} observation")
    scores = []
    for key, item in review["dimensions"].items():
        _require(isinstance(item, dict) and item.keys() == {"score", "notes", "remedy"},
                 f"Invalid rubric row for {key}")
        _note(item["notes"], f"{key} rationale")
        _require(isinstance(item["remedy"], str), f"Invalid remedy for {key}")
        score = item["score"]
        if key == "terrain_contrast" and score == "n/a":
            continue
        _require(type(score) is int and 0 <= score <= 2, f"Invalid score for {key}")
        if score < 2:
            _note(item["remedy"], f"{key} remedy")
        scores.append(score)
    _require(min(scores) >= 1 and 2 * sum(scores) >= 3 * len(scores), "Visual threshold not met")
    return f"Owner approved {len(scores)} applicable dimensions, mean {sum(scores)/len(scores):.2f}"


def assess(print_dir: Path, web_dir: Path, review: dict) -> dict:
    """Issue separate benchmark evidence. Never update the four worker reports."""
    try:
        before = _binding(print_dir, web_dir)
    except (KeyError, ValueError, TypeError, OSError, sqlite3.Error, OverflowError):
        before = None
    report = deepcopy(compare_benchmarks(print_dir, web_dir))
    if not _eligible(report):
        report["accepted"] = False
        return report
    visual = next(c for c in report["checks"] if c["id"] == "VIS-01")
    try:
        jobs, latest = _binding(print_dir, web_dir)
        _require(before == (jobs, latest), "Benchmark changed during comparison")
        blank = _blank(jobs, report)
        if review == blank:
            return report
        summary = _score(review, blank, latest)
        visual.update(verdict="pass", observation=summary, evidence=f"Local review SHA-256 {_canonical(review)}")
        report["accepted"] = True
    except (KeyError, ValueError, TypeError, OSError, sqlite3.Error, OverflowError) as error:
        visual.update(verdict="fail", observation=str(error)[:256] or type(error).__name__)
    return report
