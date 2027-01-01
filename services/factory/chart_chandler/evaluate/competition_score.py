"""A6. Distinguish spotting a crowded leg from locating and diagnosing it."""
from collections import Counter
from itertools import product

from .holdout_score import ANSWER_FIELDS, KEY_FIELDS, _assignment, _faults, _index, _outcome
from .visual_score import _controls


KINDS = ("road", "stream")
LEGS = range(4)
SPACINGS = ("closer", "wider")
MIN_PAIRS = len(LEGS) * len(SPACINGS)
MIN_RECALL = .75


def _validate(key):
    cases = _index(key, KEY_FIELDS | {"leg", "spacing"})
    # Apply the original packet and companion checks without changing that protocol.
    _assignment([{field: row[field] for field in KEY_FIELDS} for row in key])
    positions = {}
    layers = {}
    for case in key:
        pair, kind = case["pair"], case["kind"]
        leg, spacing = case["leg"], case["spacing"]
        if len(case["names"]) != 5 or kind not in (*KINDS, None):
            raise ValueError("Expected five printed names and a road, stream or control")
        if type(leg) is not int or leg not in LEGS or spacing not in SPACINGS:
            raise ValueError("Expected a leg index and a spacing class")
        if positions.setdefault(pair, (leg, spacing)) != (leg, spacing):
            raise ValueError("Mismatched leg or spacing within a pair")
        if kind is not None:
            layers[pair] = kind

    practice = Counter(layers.values()) == Counter(KINDS)
    cells = Counter((kind, *positions[pair]) for pair, kind in layers.items())
    if not practice and cells != Counter(product(KINDS, LEGS, SPACINGS)):
        raise ValueError("Expected one pair per layer, leg and spacing or one practice pair per layer")
    return cases, layers


def _classify(case, answer):
    # Reuse the packet digest and decision checks, then narrow the older screen's
    # allowed concerns to a printed name and one of the two competing networks.
    outcome = _outcome(case, answer)
    if answer is None or answer["verdict"] != "concern":
        return outcome
    if answer["feature"] not in case["names"] or answer["kind"] not in KINDS:
        return "invalid"
    if outcome == "wrong_feature" and answer["kind"] != case["kind"]:
        return "wrong_both"
    return outcome


def _diagnostics(counts):
    """Both error margins include dual errors. Each sheet still contributes one decision."""
    result = _faults(counts)
    both = counts["wrong_both"]
    localized = counts["hit"] + counts["wrong_kind"]
    layer = counts["hit"] + counts["wrong_feature"]
    return dict(result, detected=localized + counts["wrong_feature"] + both,
                localized=localized, layer_correct=layer, wrong_both=both,
                wrong_feature=counts["wrong_feature"] + both, wrong_kind=counts["wrong_kind"] + both)


def _screen(by_kind, counts):
    complete = not any(counts[k] for k in ("missing", "abstained", "invalid"))
    sufficient = all(row["total"] >= MIN_PAIRS and row["recall"] >= MIN_RECALL for row in by_kind.values())
    return dict(min_pairs_per_kind=MIN_PAIRS, min_recall_per_kind=MIN_RECALL, max_false_alarms=0,
                complete=complete, criteria_met=sufficient and complete and counts["false_alarm"] == 0)


def score(key, answers):
    """Score every assigned sheet, including unanswered packets and clear companions."""
    cases, layers = _validate(key)
    replies = _index(answers, ANSWER_FIELDS)
    if replies.keys() - cases.keys():
        raise ValueError("Answer for unassigned packet")

    legs = {leg: Counter() for leg in LEGS}
    spacings = {spacing: Counter() for spacing in SPACINGS}
    faults = {kind: Counter() for kind in KINDS}
    controls = {kind: Counter() for kind in KINDS}
    correct = Counter()
    outcomes = []
    for packet, case in cases.items():
        decision = _classify(case, replies.get(packet))
        pair = case["pair"]
        altered = case["kind"] is not None
        if altered:
            faults[layers[pair]][decision] += 1
            legs[case["leg"]][decision] += 1
            spacings[case["spacing"]][decision] += 1
        else:
            controls[layers[pair]][decision] += 1
        correct[pair] += decision == ("hit" if altered else "clear")
        outcomes.append(dict(id=packet, outcome=decision))

    matched = sum(n == 2 for n in correct.values())
    total = len(layers)
    by_kind = {kind: _diagnostics(counts) for kind, counts in faults.items()}
    altered_counts = sum(faults.values(), Counter())
    control_counts = sum(controls.values(), Counter())
    return dict(faults=_diagnostics(altered_counts), controls=_controls(control_counts),
                pairs=dict(total=total, correct=matched, accuracy=matched / total),
                by_kind=by_kind, controls_by_kind={kind: _controls(counts) for kind, counts in controls.items()},
                by_leg={str(leg + 1): _diagnostics(counts) for leg, counts in legs.items()},
                by_spacing={spacing: _diagnostics(counts) for spacing, counts in spacings.items()},
                cases=outcomes, screen=_screen(by_kind, altered_counts + control_counts))
