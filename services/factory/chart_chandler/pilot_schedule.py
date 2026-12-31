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


def _balanced_orders(groups, families):
    """Each brief appears twice in each half and at least once in every third."""
    # For each family, the row is its position in the middle block. Across
    # orders each family occupies all four positions. Columns select one of
    # its three shuffled briefs for each block. All of block one and the
    # first two rows of block two cover every brief twice. Cyclic offsets
    # keep neighboring families distinct at the two block boundaries.
    slots = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (2, 1, 0))
    for i in range(4):
        middle = _rotate(families, i)
        yield [groups[middle[pos]][slots[pos][block]]
               for block, offset in enumerate((3, 0, 2))
               for pos in _rotate(list(range(4)), offset)]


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
    imprints = {c["requirements"].get("imprint") for c in cases}
    if imprints not in ({None}, {"neutral"}):
        raise ValueError("Inconsistent imprint across tasks")
    masked = imprints == {"neutral"}
    if masked and (len(arms) != 1 or len({c["requirements"]["geography"]["source"] for c in cases}) != 12):
        raise ValueError("Only one exposure per geography is supported in a masked order")
    orders = _balanced_orders(groups, families) if masked else _orders(groups, families, cases, rng)
    domain = "pilot-item-2" if masked else "pilot-item-1"
    for i, order in enumerate(orders):
        for brief in order:
            for condition in _rotate(arms, i + initial[brief]):
                code = digest([domain, seed, SLOTS[i], brief, condition])[:16]
                rows.append(dict(code=code, slot=SLOTS[i], brief=brief, condition=condition,
                                 order=_rotate(choices[brief], i)))
    if len({r["code"] for r in rows}) != len(rows):
        raise ValueError("Duplicate presentation code")
    return rows


# Orthogonal assignments for the 4 x 12 positions in _balanced_orders.
# Each block contains all four styles. Each brief sees all four across
# orders. Equal counts of every answer
# position within each style prevent a style from predicting the key.
# Both alphabets are permuted independently for every seed.
EDITIONS = ("field", "classic", "transit", "alpine")
_STYLE = ("201313023201", "321021303120", "130210232301", "213031020213")
_POSITION = ("213310032210", "213033120210", "223013013012", "003210223113")


# Two of each composition per four-task block. Each brief sees each
# composition twice and every pair of editions shares a composition equally
# often. Balance the answer position within each composition as well.
COMPOSITIONS = ("folio", "frieze")
_LAYOUT = ("101001101010", "101010010101", "001100110101", "110010011010")
_LAYOUT_POSITION = ("301102130223", "023102320113", "020321211330", "113223003021")


# Binary factor assignments aligned with _balanced_orders, _STYLE and
# _LAYOUT_POSITION. Each brief has two of each level. Across the 48 scored
# rows every (layout, renderer, ink, symbol) combination appears three times.
TREATMENTS = {"pipeline": ("reportlab", "press"), "inks": ("standard", "alternative"),
              "symbols": ("round", "diamond")}
_FACTORS = {
    "pipeline": ("101001101001", "010110011001", "101010101010", "011011000101"),
    "inks": ("110010110010", "010011001110", "011010010110", "010011011001"),
    "symbols": ("111001010010", "001001101101", "101110011000", "100110100101"),
}


STAGES = {"preparation": ("atlas", "survey"), "lettering": ("classic", "compositor"),
          "rasterizer": ("pdfium", "poppler")}
# Three additional columns found by pairing six-brief halves of the design.
# Each column splits each brief, order, edition, answer position and earlier
# binary factor equally. The eight joint stage settings occur six times each.
_STAGE_BITS = {
    "preparation": ("101010100110", "111100101000", "100010110011", "101100011001"),
    "lettering": ("100100111100", "100101011100", "100110110100", "010101101100"),
    "rasterizer": ("100001110101", "110001010101", "111001010001", "101001110001"),
}


def assign_treatments(rows, seed, *, practice=False, staged=False):
    """Use independent seeded permutations of the two levels on each axis."""
    _assign(rows, seed, practice, TREATMENTS, _FACTORS, 5)
    if staged:
        _assign(rows, seed, practice, STAGES, _STAGE_BITS, 6)


def _assign(rows, seed, practice, axes, matrix, revision):
    rng = Random(digest([f"pilot-factors-{revision}", seed, practice]))
    levels = {k: rng.sample(v, 2) for k, v in axes.items()}
    if practice:
        # Cross the three axes pairwise on four teaching maps. Each task
        # retains its own artwork while its position rotates between orders.
        examples = sorted({r["brief"] for r in rows})
        teaching = dict(zip(examples, rng.sample(("000", "011", "101", "110"), 4), strict=True))
    for index, row in enumerate(rows):
        order, step = divmod(index, 12)
        for axis, key in enumerate(axes):
            bit = teaching[row["brief"]][axis] if practice else matrix[key][order][step]
            row[key] = levels[key][int(bit)]
        row["code"] = digest([f"pilot-item-{revision}", row])[:16]


def styled_schedule(cases, seed, *, composed=False):
    rows = schedule(cases, seed)
    by_id = {c["id"]: c for c in cases}
    rng = Random(digest(["pilot-style-3", seed]))
    styles = rng.sample(EDITIONS, 4)
    positions = rng.sample(range(4), 4)
    matrix = _LAYOUT_POSITION if composed else _POSITION
    layouts = Random(digest(["layouts-4", seed])).sample(COMPOSITIONS, 2)
    for n, row in enumerate(rows):
        slot, step = divmod(n, 12)
        brief = row["brief"]
        edition = styles[int(_STYLE[slot][step])]
        target = positions[int(matrix[slot][step])]
        order = row["order"]
        current = order.index(by_id[brief]["correct"])
        order[current], order[target] = order[target], order[current]
        identity = ["pilot-item-3", seed, slot, brief, edition]
        if composed:
            row["composition"] = layouts[int(_LAYOUT[slot][step])]
            identity = ["pilot-item-4", seed, slot, brief, edition, row["composition"]]
        row.update(edition=edition, code=digest(identity)[:16])
    return rows


def practice_schedule(cases, seed, *, composed=False):
    """A separate four-row warm-up per order, outside the measurement grid."""
    tasks = sorted(cases)
    if tasks != ["t01", "t02", "t03", "t04"]:
        raise ValueError("Expected four independent practice tasks")
    rng = Random(digest(["practice-order-3", seed]))
    pairs = list(zip(tasks, EDITIONS, strict=True))
    rng.shuffle(pairs)
    rows = [dict(slot=slot, brief=key, condition="deterministic", edition=edition,
                 code=digest(["practice-3", seed, slot, key, edition])[:16],
                 order=rng.sample(range(4), 4))
            for index, slot in enumerate(SLOTS) for key, edition in _rotate(pairs, index)]
    if composed:
        # A given practice map is the same in all four orders.
        by_task = dict(zip(tasks, rng.sample(COMPOSITIONS * 2, 4), strict=True))
        for row in rows:
            row["composition"] = by_task[row["brief"]]
            row["code"] = digest(["practice-4", row["code"], row["composition"]])[:16]
    return rows


def job_key(row):
    return (row["brief"] + "-" + row["edition"] if "edition" in row else row["brief"], row["condition"])


def deck(rows, slot, cases, evidence, *, practice=()):
    """Build the public projection. Only practice items carry solutions."""
    items, examples = [], []
    for row in (*rows, *practice):
        if row["slot"] != slot:
            continue
        case = cases[row["brief"]]
        request = case["requirements"]
        code = row["code"]
        sheets = evidence[job_key(row)]["sheets"]
        item = dict(code=code, task=request["purpose"], audience=request["audience"],
                    scale=case["scale"], question=case["question"],
                    choices=[case["choices"][n] for n in row["order"]],
                    sheets=[f"maps/{code}-{n+1:02}.png" for n in range(len(sheets))])
        if row["brief"].startswith("t"):
            examples.append(dict(item, solution=case["rationale"]))
        else:
            items.append(item)
    if practice:
        version = "s13-deck-4" if "composition" in rows[0] else "s13-deck-3"
        if "pipeline" in rows[0]:
            version = "s13-deck-6" if "rasterizer" in rows[0] else "s13-deck-5"
        return dict(version=version, practice=examples, items=items)
    masked = all(c["requirements"].get("imprint") == "neutral" for c in cases.values())
    return dict(version="s13-deck-2" if masked else "s13-deck-1", items=items)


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
    if any(row["brief"].startswith("t") for row in rows):
        raise ValueError("Practice answers cannot be scored")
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
