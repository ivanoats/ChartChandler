"""A6. Describe one reader's paired choices, keeping incomplete work blind.

Callers must pin the private key and audit the actual reader packet separately.
The public study hash binds presentation order, tasks and pixels. It cannot
authenticate private metrics or establish who entered an answer.
"""
from collections import Counter
from copy import deepcopy
import re
from statistics import median

from ..contracts import digest


_VERSION = "preference-1"
_MODE_NOTES = {
    "clearance": "Compares final proofs from the ordinary and joint road and stream clearance workflows. "
                 "The ordinary proof may already include repairs.",
    "repair": "Compares the first proof flagged for repair with the final proof of the same job.",
    "design": "Reuses the first offer for each brief as the baseline against each other offer. "
              "The other offers are never compared directly.",
}
_SIDES = ("left", "right")
_OTHER = ("tie", "neither", "unsure")
_COUNTS = ("labels", "stream_hits", "road_hits", "water_hits", "leaders",
           "stream_crossings", "road_crossings")


def _fields(row, *expected):
    if not isinstance(row, dict) or row.keys() != set(expected):
        raise ValueError(f"Expected exactly {', '.join(expected)}")


def _hex(value, size=64):
    if not isinstance(value, str) or len(value) != size or not re.fullmatch("[0-9a-f]+", value):
        raise ValueError("Invalid preference identifier or digest")


def _arm(arm):
    _fields(arm, "candidate", "pages", "metrics")
    _hex(arm["candidate"])
    pages = arm["pages"]
    if not isinstance(pages, list) or not pages:
        raise ValueError("Missing comparison sheets")
    for page in pages:
        _hex(page)
    metrics = arm["metrics"]
    _fields(metrics, *_COUNTS, "leader_total_pt")
    if any(type(metrics[name]) is not int or metrics[name] < 0 for name in _COUNTS):
        raise ValueError("Expected nonnegative integer measurements")
    length = metrics["leader_total_pt"]
    if type(length) not in (int, float) or not 0 <= length <= 2**53 - 1:
        raise ValueError("Invalid leader length")


def _views(views, sheet_count):
    _fields(views, *_SIDES)
    for side in _SIDES:
        sheets = views[side]
        if not isinstance(sheets, list) or len(sheets) != sheet_count:
            raise ValueError("Expected one view per sheet on each side")
        for sheet in sheets:
            _fields(sheet, "top", "description")
            top = sheet["top"]
            if type(top) not in (int, float) or not 0 <= top < 1:
                raise ValueError("Invalid sheet frame position")
            if not isinstance(sheet["description"], str) or not sheet["description"].strip():
                raise ValueError("Missing sheet description")


def _presentation(pair):
    _fields(pair, "id", "task", "audience", "challenger", "baseline", "alternative", "views")
    _hex(pair["id"], 24)
    if pair["challenger"] not in _SIDES:
        raise ValueError("Invalid alternative position")
    for name in ("task", "audience"):
        if not isinstance(pair[name], str) or not pair[name].strip():
            raise ValueError("Expected a reading task and audience")
    left, right = pair["baseline"], pair["alternative"]
    _arm(left)
    _arm(right)
    if left["candidate"] == right["candidate"] or left["pages"] == right["pages"]:
        raise ValueError("Expected distinct maps")
    if (len(left["pages"]) != len(right["pages"])
            or left["metrics"]["labels"] != right["metrics"]["labels"]):
        raise ValueError("Paired maps require matching sheet and label counts")
    if pair["challenger"] == "left":
        left, right = right, left
    _views(pair["views"], len(left["pages"]))
    return dict(id=pair["id"], task=pair["task"], audience=pair["audience"],
                left=left["pages"], right=right["pages"], views=pair["views"])


def _study(key):
    _fields(key, "version", "study", "mode", "pairs")
    if key["version"] != _VERSION or key["mode"] not in tuple(_MODE_NOTES):
        raise ValueError("Unknown preference protocol or mode")
    pairs = key["pairs"]
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("Expected at least one comparison")
    shown = [_presentation(pair) for pair in pairs]
    if len({pair["id"] for pair in pairs}) != len(pairs):
        raise ValueError("Repeated comparison ID")
    proofs = {}
    for pair in pairs:
        for arm in (pair["baseline"], pair["alternative"]):
            if proofs.setdefault(arm["candidate"], arm) != arm:
                raise ValueError("Conflicting sheets or metrics for one candidate")
    unique = {frozenset((tuple(item["left"]), tuple(item["right"]))) for item in shown}
    if len(unique) != len(pairs):
        raise ValueError("Repeated pair of maps")
    assigned = Counter(pair["challenger"] for pair in pairs)
    if abs(assigned["left"] - assigned["right"]) > 1:
        raise ValueError("Unbalanced alternative positions")
    if key["study"] != digest(dict(version=_VERSION, pairs=shown)):
        raise ValueError("Presentation does not match the study")


def _response(pair, row):
    _fields(row, "id", "choice", "note", "active_ms", "pages")
    if row["id"] != pair["id"]:
        raise ValueError("Comparison ID or display order mismatch")
    if row["choice"] not in (*_SIDES, *_OTHER, None):
        raise ValueError("Unknown preference choice")
    if not isinstance(row["note"], str) or len(row["note"]) > 1000:
        raise ValueError("Expected a note of at most 1000 characters")
    if type(row["active_ms"]) is not int or not 0 <= row["active_ms"] <= 86_400_000:
        raise ValueError("Invalid active time")
    pages = row["pages"]
    n = len(pair["baseline"]["pages"])
    if not isinstance(pages, list) or any(type(p) is not int or not 1 <= p <= n for p in pages):
        raise ValueError("Invalid visited sheet")
    if len(set(pages)) != len(pages):
        raise ValueError("Duplicate visited sheet")
    if row["choice"] is not None and len(pages) != n:
        raise ValueError("An answer requires every sheet")


def _detail(pair, row):
    outcome = row["choice"]
    if outcome in _SIDES:
        outcome = "alternative" if outcome == pair["challenger"] else "baseline"
    baseline, alternative = pair["baseline"], pair["alternative"]
    delta = {name: value - baseline["metrics"][name]
             for name, value in alternative["metrics"].items()}
    delta["leader_total_pt"] = round(delta["leader_total_pt"], 4)
    return dict(id=pair["id"], task=pair["task"], audience=pair["audience"],
                choice=row["choice"], outcome=outcome, alternative_position=pair["challenger"],
                active_ms=row["active_ms"], note=row["note"], baseline=deepcopy(baseline),
                alternative=deepcopy(alternative), delta=delta)


def score(key: dict, export: dict) -> dict:
    """Only unblind a complete export. Deltas are alternative minus baseline."""
    _study(key)
    _fields(export, "version", "study", "responses")
    if export["version"] != _VERSION or export["study"] != key["study"]:
        raise ValueError("Answers belong to another study or protocol")
    pairs, rows = key["pairs"], export["responses"]
    if not isinstance(rows, list) or len(rows) != len(pairs):
        raise ValueError("Expected one response per pair, including blanks")
    for pair, row in zip(pairs, rows, strict=True):
        _response(pair, row)
    answers = Counter(row["choice"] for row in rows)
    times = [row["active_ms"] for row in rows]
    report = dict(version=_VERSION, study=key["study"], advisory_only=True,
                  complete=answers[None] == 0, assigned=len(rows), unanswered=answers[None],
                  answered=len(rows) - answers[None], active_ms=sum(times),
                  responses_sha256=digest(export))
    if not report["complete"]:
        return report

    details = [_detail(pair, row) for pair, row in zip(pairs, rows, strict=True)]
    outcomes = Counter(item["outcome"] for item in details)
    decisive = outcomes["alternative"] + outcomes["baseline"]
    report.update(mode=key["mode"], mode_note=_MODE_NOTES[key["mode"]],
                  timing_note="Active time is approximate per pair and includes note taking.",
                  share_note="The share describes only this reader's decisive choices. "
                             "Choices from one reader are not independent observations.",
                  positions={s: answers[s] for s in _SIDES},
                  counts={k: outcomes[k] for k in ("baseline", "alternative", *_OTHER)},
                  decisive=decisive, median_active_ms=median(times), pairs=details,
                  alternative_share_of_decisive=outcomes["alternative"] / decisive if decisive else None)
    return report
