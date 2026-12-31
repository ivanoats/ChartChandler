"""Read-only, within-brief comparison of measured atlas candidates. No review authority."""
from collections import defaultdict
from itertools import combinations, product
from math import dist, inf
import re

from .color import delta_e00
from .registry import _lab, _SIMULATIONS


_LIMITS = dict(palette=2.0, labels=.01, symbols=.005, frame=.01)
_SHA = re.compile(r"[a-f0-9]{64}")


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def _coordinates(value, size):
    return (isinstance(value, (tuple, list)) and len(value) == size
            and all(type(x) in (int, float) and 0 <= x <= 1 for x in value))


def _validate(item):
    if (not isinstance(item, dict) or not _name(item.get("id")) or not _name(item.get("task"))
            or not _name(item.get("geography")) or not _SHA.fullmatch(item["geography"])):
        raise ValueError("Invalid candidate identity")
    pages, hashes, palette = item.get("pages"), item.get("hashes"), item.get("palette")
    if (not isinstance(pages, list) or not pages or not isinstance(hashes, list)
            or len(pages) != len(hashes) or not all(_name(h) and _SHA.fullmatch(h) for h in hashes)):
        raise ValueError("Expected one ordered sheet digest per page")
    if (not isinstance(palette, dict) or not palette or not all(
            _name(k) and _name(v) and re.fullmatch(r"#[a-fA-F0-9]{6}", v) for k, v in palette.items())):
        raise ValueError("Invalid palette roles")
    for page in pages:
        if not isinstance(page, dict) or not _name(page.get("shape")) or not _coordinates(page.get("frame"), 4):
            raise ValueError("Invalid sheet measurements")
        x0, y0, x1, y1 = page["frame"]
        if x0 >= x1 or y0 >= y1:
            raise ValueError("Invalid map frame")
        for layer in ("labels", "symbols"):
            marks = page.get(layer)
            if not isinstance(marks, dict) or not all(_name(k) and _coordinates(v, 2) for k, v in marks.items()):
                raise ValueError(f"Invalid normalized {layer}")


def _swatch(first, second):
    # Equal swatches should report exactly zero even for near-neutral Lab
    # values where phase arithmetic can leave a tiny floating point residue.
    if first.upper() == second.upper():
        return 0.
    matrix = _SIMULATIONS["unaltered"]
    return delta_e00(_lab(first, matrix), _lab(second, matrix))


def _compare(left, right):
    missing, pages = [], []
    a, b = left["palette"], right["palette"]
    roles = {k: _swatch(a[k], b[k]) for k in sorted(a.keys() & b.keys())}
    count = max(len(left["pages"]), len(right["pages"]))
    for side, candidate in (("left", left), ("right", right)):
        missing.extend(f"{side}.palette.{k}" for k in sorted((a.keys() | b.keys()) - candidate["palette"].keys()))
        missing.extend(f"{side}.pages.{n}" for n in range(len(candidate["pages"]) + 1, count + 1))

    for n, (a, b) in enumerate(zip(left["pages"], right["pages"]), 1):
        # Frame position is counted once. Mark locations already use their own frame as origin.
        frame = max(dist((a["frame"][x], a["frame"][y]), (b["frame"][x], b["frame"][y]))
                    for x, y in product((0, 2), (1, 3)))
        page = dict(page=n, frame=frame, shape_changed=a["shape"] != b["shape"])
        stops = a["labels"].keys() | a["symbols"].keys() | b["labels"].keys() | b["symbols"].keys()
        for layer in ("labels", "symbols"):
            for side, marks in (("left", a[layer]), ("right", b[layer])):
                missing.extend(f"{side}.pages.{n}.{layer}.{key}" for key in sorted(stops - marks.keys()))
            page[layer] = {key: dist(a[layer][key], b[layer][key])
                           for key in sorted(a[layer].keys() & b[layer].keys())}
        pages.append(page)

    result = dict(left=left["id"], right=right["id"], exact=left["hashes"] == right["hashes"],
                  roles=roles, pages=pages, missing=missing, shape_changed=any(p["shape_changed"] for p in pages),
                  palette=max(roles.values(), default=0.), frame=max(p["frame"] for p in pages))
    for layer in ("labels", "symbols"):
        result[layer] = max((d for p in pages for d in p[layer].values()), default=0.)
    # Absorb subtraction noise at inclusive boundaries, without rounding the reported measurements.
    result["close"] = not missing and not result["shape_changed"] and _ratio(result) <= 1 + 1e-12
    return result


def _ratio(pair):
    return max(pair[key] / limit for key, limit in _LIMITS.items())


def _clusters(ids, pairs):
    """Complete linkage. A chain of close neighbours cannot hide distant endpoints."""
    distances = {frozenset((p["left"], p["right"])): _ratio(p) if p["close"] else inf for p in pairs}
    groups = [[key] for key in ids]
    while len(groups) > 1:
        # A lexical tie break depends only on candidate IDs, never input order.
        worst, a, b = min((max(distances[frozenset(pair)] for pair in product(x, y)), x, y)
                          for x, y in combinations(groups, 2))
        if worst == inf:
            break
        groups.remove(a)
        groups.remove(b)
        groups.append(sorted(a + b))
        groups.sort()
    return groups


def _group(task, geography, records):
    records.sort(key=lambda r: r["id"])
    exact = defaultdict(list)
    for item in records:
        exact[tuple(item["hashes"])].append(item["id"])
    pairs = [_compare(a, b) for a, b in combinations(records, 2)]
    neighbors = {p[side] for p in pairs if p["close"] for side in ("left", "right")}
    ids = [item["id"] for item in records]
    clusters = _clusters(ids, pairs)
    return dict(task=task, geography=geography, candidates=ids, exact_groups=list(exact.values()),
                clusters=clusters, close_neighbors=len(neighbors), effective_designs=len(clusters), pairs=pairs)


def summarize(candidates):
    """Compare ordered sheet sets only within the same task and geographic source."""
    grouped, seen = defaultdict(list), set()
    for item in candidates:
        _validate(item)
        if item["id"] in seen:
            raise ValueError("Repeated candidate ID")
        seen.add(item["id"])
        grouped[item["task"], item["geography"]].append(item)
    if not seen:
        raise ValueError("Expected measured candidates")
    method = dict(thresholds=_LIMITS.copy(), palette="CIEDE2000, sRGB to CIELAB D65, unit factors",
                  marks="Maximum Euclidean distance in frame fractions by sheet and stop ID",
                  frame="Maximum corner displacement in page fractions",
                  missing="Unmatched roles, sheets or marks and different symbol shapes preclude a close pair",
                  clustering="Complete linkage by maximum threshold ratio, ties by candidate ID")
    return dict(method=method, groups=[_group(*key, grouped[key]) for key in sorted(grouped)])
