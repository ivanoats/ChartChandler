"""A6. Compare point choices on matched backgrounds at a fixed label offset."""
from collections import Counter
from itertools import product
import re

from .holdout_score import _index, _text


FAMILIES = ("island", "woodland")
SIDES = ("left", "right")
CONDITIONS = ("neutral", "supporting", "opposing")
KEY_FIELDS = {"id", "sha256", "group", "family", "target", "condition", "name"}
ANSWER_FIELDS = {"id", "sha256", "choice"}
OUTCOMES = ("correct", "wrong", "unsure", "invalid", "missing")


def index_records(records):
    """Index raw replies by packet ID before decoding the individual choices."""
    return _index(records, {"id", "sha256", "reply"})


def _assignment(cases):
    """Require complete triplets and one separate control per family and target side."""
    pins, groups, identities = set(), {}, {}
    for packet, row in cases.items():
        group, pin = row["group"], row["sha256"]
        if not all(isinstance(v, str) and re.fullmatch("[0-9a-f]{24}", v) for v in (packet, group)):
            raise ValueError("Invalid packet or group ID")
        if not isinstance(pin, str) or not re.fullmatch("[0-9a-f]{64}", pin) or pin in pins:
            raise ValueError("Invalid or repeated packet digest")
        pins.add(pin)
        identity = row["family"], row["target"], row["name"]
        if row["family"] not in FAMILIES or row["target"] not in SIDES or not _text(row["name"]):
            raise ValueError("Expected a map family, target side and printed name")
        if identities.setdefault(group, identity) != identity:
            raise ValueError("Group changed family, target or name")
        condition = row["condition"]
        members = groups.setdefault(group, {})
        if condition not in (*CONDITIONS, "control") or condition in members:
            raise ValueError("Unexpected or repeated condition")
        members[condition] = packet

    controls, triplets = Counter(), Counter()
    for group, members in groups.items():
        cell = identities[group][:2]
        if members.keys() == {"control"}:
            controls[cell] += 1
        elif members.keys() == set(CONDITIONS):
            triplets[cell] += 1
        else:
            raise ValueError("Expected a complete triplet or a standalone control")
    cells = Counter(product(FAMILIES, SIDES))
    if controls != cells or triplets not in (cells, cells + cells + cells):
        raise ValueError("Unbalanced context assignment")
    return "practice" if triplets == cells else "study"


def _outcome(case, reply):
    if reply is None:
        return "missing"
    if reply["sha256"] != case["sha256"]:
        raise ValueError("Answer refers to a different packet")
    choice = reply["choice"]
    if choice in SIDES:
        return "correct" if choice == case["target"] else "wrong"
    return "unsure" if choice == "unsure" else "invalid"


def _counts(rows):
    """Report all assigned accuracy and, separately, accuracy given a left or right choice."""
    outcomes = Counter(row["outcome"] for row in rows)
    choices = Counter(row["choice"] for row in rows)
    committed = outcomes["correct"] + outcomes["wrong"]
    return dict(total=len(rows), accuracy=outcomes["correct"] / len(rows),
                committed_accuracy=outcomes["correct"] / committed if committed else None,
                **{key: outcomes[key] for key in OUTCOMES}, **{side: choices[side] for side in SIDES})


def _changes(neutral, variant):
    """Measure every change from neutral to this treatment.

    Gains and losses include nonanswers. Separate committed side switches,
    changes to or from unsure and changes involving missing or invalid replies.
    Missing to invalid counts once. Unchanged nonresponses do not count.
    """
    counts = Counter((before, variant[group]) for group, before in neutral.items())
    gains = sum(n for (a, b), n in counts.items() if a != "correct" and b == "correct")
    losses = sum(n for (a, b), n in counts.items() if a == "correct" and b != "correct")
    nonresponses = ("missing", "invalid")
    changes = sum(n for (a, b), n in counts.items() if a != b and (a in nonresponses or b in nonresponses))
    return dict(total=len(neutral), gains=gains, losses=losses, persistent_correct=counts["correct", "correct"],
                wrong_way_switches=counts["correct", "wrong"], corrections=counts["wrong", "correct"],
                unsure_to_wrong=counts["unsure", "wrong"], wrong_to_unsure=counts["wrong", "unsure"],
                unsure_to_correct=counts["unsure", "correct"], correct_to_unsure=counts["correct", "unsure"],
                nonresponse_changes=changes,
                net_change=gains - losses, accuracy_delta=(gains - losses) / len(neutral),
                matrix=[dict(before=a, after=b, count=n) for (a, b), n in sorted(counts.items())])


def _summary(rows):
    sets = {kind: [r for r in rows if r["condition"] == kind] for kind in (*CONDITIONS, "control")}
    outcomes = {kind: {r["group"]: r["outcome"] for r in sets[kind]} for kind in CONDITIONS}
    return dict(by_condition={kind: _counts(sets[kind]) for kind in CONDITIONS},
                controls=_counts(sets["control"]),
                transitions={k: _changes(outcomes["neutral"], outcomes[k]) for k in CONDITIONS[1:]})


def score(key, answers):
    """Describe all assigned sheets without approving a model, map or repair."""
    cases = _index(key, KEY_FIELDS)
    mode = _assignment(cases)
    replies = _index(answers, ANSWER_FIELDS)
    if replies.keys() - cases.keys():
        raise ValueError("Answer for unassigned packet")
    rows = []
    for packet, case in cases.items():
        reply = replies.get(packet)
        outcome = _outcome(case, reply)
        choice = None if outcome in ("missing", "invalid") else reply["choice"]
        rows.append(dict(id=packet, group=case["group"], family=case["family"], condition=case["condition"],
                         target=case["target"], choice=choice, outcome=outcome))
    families = {f: _summary([r for r in rows if r["family"] == f]) for f in FAMILIES}
    return dict(_summary(rows), mode=mode, by_family=families, cases=rows)
