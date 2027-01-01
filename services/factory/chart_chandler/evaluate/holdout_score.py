"""A6. Score one independent screen against the full private assignment."""
from collections import Counter, defaultdict
import re


KINDS = ("stream", "road", "water")
MIN_PAIRS = 4
MIN_RECALL = .75
KEY_FIELDS = {"id", "sha256", "pair", "names", "target", "kind"}
ANSWER_FIELDS = {"id", "sha256", "verdict", "feature", "kind"}


def _text(value):
    return isinstance(value, str) and value.strip() != ""


def _index(rows, fields):
    if not isinstance(rows, list):
        raise ValueError("Expected a list of records")
    indexed = {}
    for row in rows:
        if not isinstance(row, dict) or row.keys() != fields or not _text(row["id"]):
            raise ValueError("Malformed holdout record")
        if row["id"] in indexed:
            raise ValueError("Duplicate holdout ID")
        indexed[row["id"]] = row
    return indexed


def _check_target(case):
    names = case["names"]
    if not isinstance(names, list) or len(names) < 4 or not all(map(_text, names)):
        raise ValueError("Expected at least four printed names")
    labels = {name.strip().casefold() for name in names}
    if len(labels) != len(names) or labels.intersection(("route", "sheet")):
        raise ValueError("Ambiguous printed names")
    if case["kind"] is None and case["target"] is None:
        return
    if case["kind"] not in KINDS or case["target"] not in names:
        raise ValueError("Expected a supported fault at one named stop")


def _assignment(key):
    cases = _index(key, KEY_FIELDS)
    if not cases:
        raise ValueError("Empty holdout key")
    pairs = defaultdict(list)
    seen = set()
    for case in key:
        pin = case["sha256"]
        if not isinstance(pin, str) or not re.fullmatch("[a-f0-9]{64}", pin) or pin in seen:
            raise ValueError("Invalid or duplicate packet digest")
        seen.add(pin)
        if not _text(case["pair"]):
            raise ValueError("Missing pair ID")
        _check_target(case)
        pairs[case["pair"]].append(case)
    for pair in pairs.values():
        if len(pair) != 2 or sum(case["kind"] is None for case in pair) != 1:
            raise ValueError("Each pair requires one control and one fault")
        if set(pair[0]["names"]) != set(pair[1]["names"]):
            raise ValueError("Pair has different printed names")
    return cases


def _outcome(case, answer):
    if answer is None:
        return "missing"
    if answer["sha256"] != case["sha256"]:
        raise ValueError("Answer refers to a different packet")
    feature, kind = answer["feature"], answer["kind"]
    if answer["verdict"] in ("clear", "abstain") and feature is None and kind is None:
        return "clear" if answer["verdict"] == "clear" else "abstained"
    if answer["verdict"] != "concern" or kind not in KINDS or feature not in (*case["names"], "route", "sheet"):
        return "invalid"
    if case["target"] is None:
        return "false_alarm"
    # Classify once. A wrong stop takes precedence over the wrong layer.
    if feature != case["target"]:
        return "wrong_feature"
    return "hit" if kind == case["kind"] else "wrong_kind"


def _faults(counts):
    total = counts.total()
    hits = counts["hit"]
    return dict(total=total, hits=hits, misses=total-hits, wrong_feature=counts["wrong_feature"],
                wrong_kind=counts["wrong_kind"], clear=counts["clear"], abstained=counts["abstained"],
                missing=counts["missing"], invalid=counts["invalid"], recall=hits/total if total else None)


def score(key, answers):
    """Reject broken packet bindings. Keep invalid judgments in the assigned denominators."""
    cases = _assignment(key)
    replies = _index(answers, ANSWER_FIELDS)
    if replies.keys() - cases.keys():
        raise ValueError("Answer for unassigned packet")
    rows = []
    correct = Counter()
    controls = Counter()
    faults = Counter()
    groups = {kind: Counter() for kind in KINDS}
    for packet, case in cases.items():
        outcome = _outcome(case, replies.get(packet))
        kind = case["kind"]
        rows.append(dict(id=packet, outcome=outcome))
        if kind is None:
            controls[outcome] += 1
            correct[case["pair"]] += outcome == "clear"
        else:
            faults[outcome] += 1
            groups[kind][outcome] += 1
            correct[case["pair"]] += outcome == "hit"

    total = controls.total()
    matched = sum(n == 2 for n in correct.values())
    clean = dict(total=total, clear=controls["clear"], false_alarms=controls["false_alarm"],
                 abstained=controls["abstained"], missing=controls["missing"], invalid=controls["invalid"],
                 false_alarm_rate=controls["false_alarm"]/total, clear_rate=controls["clear"]/total)
    # Four pairs allow one miss per layer at 75%. Do not trade false alarms on
    # clean maps or skipped assignments for recall. This only screens for further study.
    covered = all(c.total() >= MIN_PAIRS for c in groups.values())
    sufficient = all(c["hit"] >= c.total() * MIN_RECALL for c in groups.values())
    complete = not any(faults[k] or controls[k] for k in ("missing", "abstained", "invalid"))
    screen = dict(min_pairs_per_kind=MIN_PAIRS, min_recall_per_kind=MIN_RECALL, max_false_alarms=0, complete=complete,
                  criteria_met=covered and sufficient and complete and controls["false_alarm"] == 0)
    return dict(faults=_faults(faults), controls=clean, pairs=dict(total=total, correct=matched, accuracy=matched/total),
                by_kind={kind: _faults(c) for kind, c in groups.items()}, cases=rows, screen=screen)
