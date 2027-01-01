"""A6. Score the first concern chosen freely and coded before opening the key."""
from collections import Counter
from itertools import product
import re

from .holdout_score import ANSWER_FIELDS, KEY_FIELDS, _check_target, _faults, _index, _text
from .visual_score import _controls


FAMILIES = ("transit", "ferry", "hike")
KINDS = ("association", "contrast")
MIN_PAIRS = 2 * len(FAMILIES)
MIN_RECALL = .75


def _validate(case, pins):
    _check_target(dict(names=case["names"], kind=None, target=None))
    if len(case["names"]) != 6 or not _text(case["pair"]) or case["family"] not in FAMILIES:
        raise ValueError("Expected six printed names, a pair ID and a supported map family")
    pin = case["sha256"]
    if not isinstance(pin, str) or not re.fullmatch("[a-f0-9]{64}", pin) or pin in pins:
        raise ValueError("Invalid or duplicate packet digest")
    pins.add(pin)
    if case["kind"] is None and case["target"] is None:
        return
    if case["kind"] not in KINDS or case["target"] not in case["names"]:
        raise ValueError("Expected a seeded concern at one printed name")


def _pairs(cases):
    altered, controls, pins = {}, {}, set()
    for case in cases.values():
        _validate(case, pins)
        group = controls if case["kind"] is None else altered
        if case["pair"] in group:
            raise ValueError("Repeated pair member")
        group[case["pair"]] = case
    if altered.keys() != controls.keys():
        raise ValueError("Missing companion")
    cells = Counter((row["family"], row["kind"]) for row in altered.values())
    practice = Counter(product(FAMILIES, KINDS))
    if cells not in (practice, practice + practice):
        raise ValueError("Expected one practice pair or two study pairs per family and kind")
    for pair, fault in altered.items():
        clean = controls[pair]
        if clean["family"] != fault["family"] or set(clean["names"]) != set(fault["names"]):
            raise ValueError("Pair has different families or names")
        yield fault, clean


def _classify(case, answer):
    if answer is None:
        return "missing"
    if answer["sha256"] != case["sha256"]:
        raise ValueError("Answer refers to a different packet")
    verdict, kind, feature = answer["verdict"], answer["kind"], answer["feature"]
    if verdict in ("clear", "abstain") and kind is None and feature is None:
        return "clear" if verdict == "clear" else "abstained"
    if verdict != "concern" or kind not in (*KINDS, "other", "unresolved") or (feature is not None and not _text(feature)):
        return "invalid"
    if kind == "unresolved":
        return "unresolved"
    if case["kind"] is None:
        return "other_concern" if kind == "other" else "false_alarm"
    if feature != case["target"]:
        return "wrong_feature" if kind == case["kind"] else "wrong_both"
    return "hit" if kind == case["kind"] else "wrong_kind"


def _diagnostics(counts, unresolved_localized):
    # The two error margins overlap. Each sheet still contributes only one outcome.
    result = _faults(counts)
    both = counts["wrong_both"]
    return dict(result, unresolved=counts["unresolved"], unresolved_localized=unresolved_localized,
                localized=counts["hit"] + counts["wrong_kind"] + unresolved_localized,
                reason_correct=counts["hit"] + counts["wrong_feature"], wrong_both=both,
                wrong_feature=counts["wrong_feature"] + both, wrong_kind=counts["wrong_kind"] + both)


def _companions(counts):
    # A different priority needs review. It earns neither a clear nor a false alarm.
    return dict(_controls(counts), other_concerns=counts["other_concern"], unresolved=counts["unresolved"])


def _summary(pairs, outcomes, replies):
    altered = {kind: Counter() for kind in KINDS}
    controls = {kind: Counter() for kind in KINDS}
    unresolved_localized = Counter()
    matched = 0
    for fault, control in pairs:
        kind = fault["kind"]
        hit, clean = outcomes[fault["id"]], outcomes[control["id"]]
        # The place comes directly from the answer even when the analysts dispute its reason.
        if hit == "unresolved" and replies[fault["id"]]["feature"] == fault["target"]:
            unresolved_localized[kind] += 1
        altered[kind][hit] += 1
        controls[kind][clean] += 1
        matched += hit == "hit" and clean == "clear"
    return dict(faults=_diagnostics(sum(altered.values(), Counter()), unresolved_localized.total()),
                controls=_companions(sum(controls.values(), Counter())),
                pairs=dict(total=len(pairs), correct=matched, accuracy=matched/len(pairs)),
                by_kind={k: _diagnostics(v, unresolved_localized[k]) for k, v in altered.items()},
                controls_by_kind={k: _companions(v) for k, v in controls.items()})


def score(key, answers):
    """Measure agreement with seeded changes. No result approves a map or a repair."""
    cases = _index(key, KEY_FIELDS | {"family"})
    pairs = list(_pairs(cases))
    replies = _index(answers, ANSWER_FIELDS)
    if replies.keys() - cases.keys():
        raise ValueError("Answer for unassigned packet")
    outcomes = {i: _classify(case, replies.get(i)) for i, case in cases.items()}
    result = _summary(pairs, outcomes, replies)
    complete = not {"missing", "abstained", "invalid", "unresolved"}.intersection(outcomes.values())
    sufficient = all(group["total"] >= MIN_PAIRS and group["recall"] >= MIN_RECALL
                     for group in result["by_kind"].values())
    screen = dict(min_pairs_per_kind=MIN_PAIRS, min_recall_per_kind=MIN_RECALL, max_false_alarms=0,
                  complete=complete, criteria_met=complete and sufficient and not result["controls"]["false_alarms"])
    families = {family: _summary([pair for pair in pairs if pair[0]["family"] == family], outcomes, replies)
                for family in FAMILIES}
    return dict(result, by_family=families, cases=[dict(id=i, outcome=v) for i, v in outcomes.items()], screen=screen)
