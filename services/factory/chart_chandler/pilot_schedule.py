"""Opaque, reproducible presentation orders for the S13 software rehearsal."""
from collections import Counter, defaultdict
from itertools import permutations, product
from random import Random

from .contracts import digest

SLOTS = ("sim-1", "sim-2", "sim-3", "sim-4")
DIMENSIONS = ("geographic_integrity", "cartographic_craft", "aesthetic_quality",
              "communication_effectiveness")


def _rotate(values, offset):
    offset %= len(values)
    return values[offset:] + values[:offset]


def _orders(groups, families, cases, rng):
    """Separate repeat exposures to the same geography and scale by two tasks."""
    plates = {c["id"]: (c["requirements"]["geography"]["source"], c["scale"]) for c in cases}
    # Six permutations per family, bounded at 6**4 combinations for a slot.
    permutations_by_family = [list(permutations(groups[f])) for f in families]
    exposure = Counter()
    for slot in range(len(SLOTS)):
        feasible = []
        for sequences in product(*permutations_by_family):
            order = [sequences[(i + slot + block) % 4][block] for block in range(3) for i in range(4)]
            if any(plates[key] == plates[order[j]] for i, key in enumerate(order)
                   for j in range(max(0, i-2), i)):
                continue
            penalty = sum(exposure[key, i // 4] for i, key in enumerate(order))
            feasible.append((penalty, rng.random(), order))
        if not feasible:
            raise ValueError("Cannot separate repeated atlas exposures")
        order = min(feasible)[2]
        exposure.update((key, i // 4) for i, key in enumerate(order))
        yield order


def schedule(cases, seed, conditions=("deterministic",)):
    """Block by purpose. Rotate tasks, choice positions and matched condition order.

    The returned records are private. Neither the seed nor the crosswalk belongs
    in a blinded deck. Only the deterministic condition is currently executable.
    """
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Expected an unsigned 32-bit rehearsal seed")
    if not conditions or len(set(conditions)) != len(conditions) or len(conditions) > len(SLOTS):
        raise ValueError("Expected one to four distinct comparison conditions")
    groups = defaultdict(list)
    for case in cases:
        groups[case["family"]].append(case["id"])
    if (len(groups) != 4 or any(len(items) != 3 for items in groups.values())
            or len({case["id"] for case in cases}) != 12):
        raise ValueError("Expected twelve unique briefs, three per purpose")

    rng = Random(digest(["pilot-order-1", seed]))
    families = sorted(groups)
    rng.shuffle(families)
    for family in families:
        groups[family].sort()
        rng.shuffle(groups[family])
    arms = sorted(conditions)
    rng.shuffle(arms)
    choices = {}
    positions = rng.sample(list(range(4)) * 3, 12)
    for case, position in zip(sorted(cases, key=lambda c: c["id"]), positions, strict=True):
        order = rng.sample(range(4), 4)
        original = order.index(case["correct"])
        order[position], order[original] = order[original], order[position]
        choices[case["id"]] = order
    # Tie the initial condition to a fixed brief, not to its changing block.
    # Each paired comparison appears first twice across the four slots.
    initial = {key: n for n, key in enumerate(rng.sample(list(choices), len(choices)))}
    rows = []
    for i, order in enumerate(_orders(groups, families, cases, rng)):
        for brief in order:
            for condition in _rotate(arms, i + initial[brief]):
                code = digest(["pilot-item-1", seed, SLOTS[i], brief, condition])[:16]
                rows.append(dict(code=code, slot=SLOTS[i], brief=brief, condition=condition,
                                 order=_rotate(choices[brief], i)))
    if len({r["code"] for r in rows}) != len(rows):
        raise ValueError("Duplicate presentation code")
    return rows


def deck(rows, slot, cases, evidence):
    """Build the closed public projection. It contains neither scores nor keys."""
    items = []
    for row in rows:
        if row["slot"] != slot:
            continue
        case = cases[row["brief"]]
        request = case["requirements"]
        code = row["code"]
        sheets = evidence[(row["brief"], row["condition"])]["sheets"]
        items.append(dict(code=code, task=request["purpose"], audience=request["audience"],
                          scale=case["scale"], question=case["question"],
                          choices=[case["choices"][n] for n in row["order"]],
                          sheets=[f"maps/{code}-{n+1:02}.png" for n in range(len(sheets))]))
    return dict(version="s13-deck-1", items=items)


def simulate(rows, cases, seed):
    """Generate indexed software fixtures. No participant response input."""
    rng = Random(digest(["pilot-fixture-1", seed]))
    answers = []
    for row in rows:
        # A patterned mix of correct responses and distractors tests the
        # private answer join. Times and ratings are arbitrary test values.
        key = cases[row["brief"]]["correct"]
        option = (key + rng.choice([0, 0, 0, 1, 2, 3])) % 4
        answers.append(dict(code=row["code"], choice=row["order"].index(option),
                            seconds=rng.randint(12, 70), confidence=rng.randint(1, 5),
                            ratings={d: rng.randint(1, 5) for d in DIMENSIONS}))
    return answers


def score(rows, cases, answers):
    """Decode only a complete, one-to-one fixture using the assigned permutations."""
    keyed = {a["code"]: a for a in answers}
    if len(keyed) != len(answers) or len(rows) != len(keyed) or set(keyed) != {r["code"] for r in rows}:
        raise ValueError("Missing, repeated or unassigned answer")
    observations = []
    for row in rows:
        data = keyed[row["code"]]
        choice = data["choice"]
        if type(choice) is not int or choice not in range(4):
            raise ValueError("Invalid option")
        case = cases[row["brief"]]
        observations.append(dict(brief=case["id"], family=case["family"], slot=row["slot"],
                                 condition=row["condition"], correct=row["order"][choice] == case["correct"],
                                 seconds=data["seconds"], confidence=data["confidence"],
                                 ratings=data["ratings"], preference="none"))
    return observations
