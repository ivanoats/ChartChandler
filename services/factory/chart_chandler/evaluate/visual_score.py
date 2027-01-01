"""A6. Score ambiguous names and weak route hierarchy on matched print sheets."""
from collections import Counter
import re

from .holdout_score import ANSWER_FIELDS, KEY_FIELDS, _check_target, _faults, _index, _text


KINDS = ("association", "hierarchy")
MIN_PAIRS = 6
MIN_RECALL = .75


def _valid_target(kind, feature, names):
    return ((kind == "association" and feature in names)
            or (kind == "hierarchy" and feature == "route"))


def _check_case(case):
    # The original name checks exclude reserved words such as the route sentinel.
    _check_target(dict(names=case["names"], kind=None, target=None))
    if not _text(case["pair"]):
        raise ValueError("Missing pair ID")
    if case["kind"] is None and case["target"] is None:
        return
    if not _valid_target(case["kind"], case["target"], case["names"]):
        raise ValueError("Expected a printed name for association or route for hierarchy")


def _assignment(key):
    cases = _index(key, KEY_FIELDS)
    faults, controls, pins = {}, {}, set()
    for case in cases.values():
        _check_case(case)
        pin = case["sha256"]
        if not isinstance(pin, str) or not re.fullmatch("[a-f0-9]{64}", pin) or pin in pins:
            raise ValueError("Invalid or duplicate packet digest")
        pins.add(pin)
        group = controls if case["kind"] is None else faults
        if case["pair"] in group:
            raise ValueError("Repeated pair member")
        group[case["pair"]] = case
    if not faults or faults.keys() != controls.keys():
        raise ValueError("Expected paired faults and controls")
    for pair, fault in faults.items():
        if set(fault["names"]) != set(controls[pair]["names"]):
            raise ValueError("Pair has different printed names")
    return cases, faults, controls


def _outcome(case, reply):
    if reply is None:
        return "missing"
    if reply["sha256"] != case["sha256"]:
        raise ValueError("Answer refers to a different packet")
    verdict, kind, feature = reply["verdict"], reply["kind"], reply["feature"]
    if verdict in ("clear", "abstain") and kind is None and feature is None:
        return "clear" if verdict == "clear" else "abstained"
    if verdict != "concern" or not _valid_target(kind, feature, case["names"]):
        return "invalid"
    if case["kind"] is None:
        return "false_alarm"
    # A valid diagnosis for the other class counts as wrong_kind.
    # An unsupported kind/feature combination is invalid and was rejected above.
    if case["kind"] != kind:
        return "wrong_kind"
    return "hit" if feature == case["target"] else "wrong_feature"


def _controls(counts):
    total = counts.total()
    return dict(total=total, clear=counts["clear"], false_alarms=counts["false_alarm"],
                abstained=counts["abstained"], missing=counts["missing"], invalid=counts["invalid"],
                false_alarm_rate=counts["false_alarm"]/total if total else None,
                clear_rate=counts["clear"]/total if total else None)


def _screen(groups, counts):
    complete = not any(counts[k] for k in ("missing", "abstained", "invalid"))
    sufficient = all(g.total() >= MIN_PAIRS and g["hit"] >= MIN_RECALL * g.total() for g in groups.values())
    return dict(min_pairs_per_kind=MIN_PAIRS, min_recall_per_kind=MIN_RECALL, max_false_alarms=0,
                complete=complete, criteria_met=complete and sufficient and counts["false_alarm"] == 0)


def score(key, answers):
    """Bind every answer to its sheet, keeping all assigned pairs in the denominators."""
    cases, faults, controls = _assignment(key)
    replies = _index(answers, ANSWER_FIELDS)
    if replies.keys() - cases.keys():
        raise ValueError("Answer for unassigned packet")
    outcomes = {i: _outcome(case, replies.get(i)) for i, case in cases.items()}
    altered = {kind: Counter() for kind in KINDS}
    clean = {kind: Counter() for kind in KINDS}
    matched = 0
    for pair, fault in faults.items():
        kind = fault["kind"]
        detection = outcomes[fault["id"]]
        control = outcomes[controls[pair]["id"]]
        altered[kind][detection] += 1
        clean[kind][control] += 1
        matched += detection == "hit" and control == "clear"

    total = len(faults)
    counts = Counter(outcomes.values())
    return dict(faults=_faults(sum(altered.values(), Counter())),
                controls=_controls(sum(clean.values(), Counter())),
                pairs=dict(total=total, correct=matched, accuracy=matched/total),
                by_kind={k: _faults(v) for k, v in altered.items()},
                controls_by_kind={k: _controls(v) for k, v in clean.items()},
                cases=[dict(id=i, outcome=v) for i, v in outcomes.items()],
                screen=_screen(altered, counts))
