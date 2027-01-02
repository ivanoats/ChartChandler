"""Opt-in planned lettering for a sheet with both roads and streams."""

from dataclasses import replace
from functools import cache, lru_cache
from math import ceil, dist, floor, hypot

import shapely
from shapely.geometry import LineString, Point

from .clearance import Clearance

VISIT_LIMIT = 5000
PAIR_LIMIT = 2_500_000
POSITION_LIMIT = 48
COMPACT_PAIR_LIMIT = 8
TIGHTEN_SLOT_LIMIT = 4096
TIGHTEN_RADIUS = 14
MARGIN_EPSILON = .05  # print points, to allow for PDF coordinate rounding


def _crowded(a, b):
    """Separated names should not read like two rows of one label."""
    overlap = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
    gap = max(a.bounds[1] - b.bounds[3], b.bounds[1] - a.bounds[3])
    return overlap >= min(a.width, b.width) / 2 and gap < max(a.size, b.size) / 2


def _distinct(label, stop, stops):
    """Each row should clearly favour its own stop even when read on its own."""
    margin = label.size / 2
    rows = label.rows or (("", label.width),)
    for i, (_, width) in enumerate(rows):
        cx = label.row_x(width) + width / 2
        cy = label.y + (2 * i - 1) * label.spread
        x, y = stop["point"]
        own = hypot(max(0, abs(cx - x) - width / 2), max(0, abs(cy - y) - margin))
        center = hypot(cx - x, cy - y)
        for other in stops:
            if other is stop:
                continue
            a, b = other["point"]
            edge = hypot(max(0, abs(cx - a) - width / 2), max(0, abs(cy - b) - margin))
            if edge < own + margin or hypot(cx - a, cy - b) < center + margin:
                return False
    return True


def _edge_advantage(label, anchor, others):
    """Estimate the full name's text envelope, including both rows."""
    cx, cy = label.x + label.width / 2, label.y
    # Liberation Sans Bold spans about 1.12 em in the extracted PDF.
    half = label.spread + label.size * .56

    def distance(a, b):
        return hypot(max(0, abs(cx - a) - label.width / 2), max(0, abs(cy - b) - half))

    return min(distance(*point) for point in others) - distance(*anchor)


def _margins(label, anchor, others):
    """Estimate center and text-edge association for a whole name and each row."""
    if not others:
        return ()

    def margin(distance):
        return min(map(distance, others)) - distance(anchor)

    def edge(point, rect):
        x, y, width, extra = rect
        return hypot(max(0, abs(point[0] - x) - width / 2), max(0, abs(point[1] - y) - .56 * label.size - extra))

    envelope = (label.x + label.width / 2, label.y, label.width, label.spread)
    rows = []
    for i, (_, width) in enumerate(label.rows or (("", label.width),)):
        x = label.row_x(width) + width / 2
        y = label.y + (2 * i - 1) * label.spread
        rows.append((x, y, width, 0))
    return (
        margin(lambda point: dist(point, envelope[:2])),
        margin(lambda point: edge(point, envelope)),
        margin(lambda point: min(edge(point, row) for row in rows)),
        margin(lambda point: dist(point, rows[0][:2])),
        margin(lambda point: dist(point, rows[-1][:2])),
    )


def _length(label):
    return dist(*label.leader) if label.leader else 0.


def _clear_of(label, fixed):
    return not any(label.conflicts(other) or _crowded(label, other) for other in fixed)


def _can_step_beside(upper, lower):
    """Only a short first word on a nearby direct name can free the corner."""
    if lower.leader or not lower.rows or lower.stepped or lower.size != upper.size:
        return False
    return (lower.rows[1][1] - lower.rows[0][1] > .1
            and upper.x < lower.x < upper.bounds[2] and 0 < lower.y - upper.y <= 4 * upper.size)


def _compact_limits(original, moved, anchor, others):
    """Keep the stronger of two ambiguous margins and protect either positive sign."""
    prior = _margins(original, anchor, others)
    current = _margins(moved, anchor, others)
    return [min(MARGIN_EPSILON, max(a, b)) for a, b in zip(prior, current, strict=True)]


def _preserves_margins(trial, limits):
    return all(value >= bound for value, bound in zip(trial, limits, strict=True))


def _best(choices, *, checked_pairs=0):
    """Bounded branch and bound. Keep the best complete layout found.

    Pools must be sorted by ascending cost. Both the lower bound and the
    early break rely on this, including when a refinement has negative cost.
    """
    remaining = VISIT_LIMIT
    pairs = PAIR_LIMIT - checked_pairs
    limited = False
    best, total, chosen = None, float("inf"), {}

    @cache
    def envelope(label):
        a, b, c, d = label.bounds
        if label.leader:
            x, y = label.leader[0]
            return min(a, x), min(b, y), max(c, x), max(d, y)
        return a, b, c, d

    @lru_cache(maxsize=65536)
    def conflict(a, b):
        # Most candidate pairs are far apart. Only build line geometry
        # when their envelopes, including inter-label spacing, could touch.
        x0, y0, x1, y1 = envelope(a)
        xx0, yy0, xx1, yy1 = envelope(b)
        gap = max(a.size, b.size) / 2
        if x0 > xx1 + 4 or xx0 > x1 + 4 or y0 > yy1 + gap or yy0 > y1 + gap:
            return False
        return a.conflicts(b) or _crowded(a, b)

    def search(pools, cost):
        nonlocal remaining, pairs, limited, best, total
        if not pools:
            total, best = cost, chosen.copy()
            return
        # Most constrained name first. Even with no further conflicts the
        # rest of the sheet must cost at least the sum of its cheapest fits.
        key = min(pools, key=lambda k: (len(pools[k]), -pools[k][0][0]))
        bound = cost + sum(pool[0][0] for k, pool in pools.items() if k != key)
        for score, label in pools[key]:
            if score + bound >= total:
                break
            if not remaining:
                limited = True
                break
            remaining -= 1
            rest = {}
            for k, pool in pools.items():
                if k != key:
                    # Count the entire filter, including cache hits. Do not
                    # pass a partially filtered pool down the search tree.
                    if len(pool) > pairs:
                        limited = True
                        return
                    pairs -= len(pool)
                    rest[k] = [item for item in pool if not conflict(label, item[1])]
                    if not rest[k]:
                        break
            else:
                chosen[key] = label
                search(rest, cost + score)
                del chosen[key]
                if limited:
                    return

    if all(choices.values()):
        search(choices, 0.0)
        conflict.cache_clear()
        envelope.cache_clear()
    return best, limited


class NetworkClearance(Clearance):
    def __init__(self, stops, frame, route, roads, streams, water, *, font=None, press=False, shore_width=0.):
        self.font = font
        super().__init__(stops, frame, route, roads, streams, water, press=press)
        # Protect the complete backing, even outside the visible glyphs.
        # Wrapped names keep the same road margin and allow a tighter
        # stream gap of .70 pt beyond the .55 pt half-stroke.
        self.streams = streams
        self.network = shapely.union_all([roads, streams])
        # Keep a dry gap even after coordinate rounding. Leaders have a
        # 2.25 pt casing, including the caps at both ends.
        # Press rectangles can carry a .45 pt stroke. Allow for that
        # and the widest casings (2.75 pt roads and 2.15 pt streams).
        extra = .25 if press else 0
        self.pair_trim = 2 * extra
        shore = water.buffer(shore_width / 2 + .15 + extra)
        self.protected = shapely.union_all([self.blocked, shore, self.network.buffer(1.6 + extra)])
        self.compact = shapely.union_all([self.blocked, shore, roads.buffer(1.6 + extra), streams.buffer(1.25 + extra)])
        self.leader_shore = water.buffer(shore_width / 2 + 1.125 + .2)
        self.corridor = self.network.buffer(3)
        for layer in (self.protected, self.compact, self.network, self.corridor, self.leader_shore):
            shapely.prepare(layer)

    def _forms(self, stop, original, *, refine=False):
        """Consider one and two lines within a shared budget for the stop."""
        words = stop.get("name", "").split(" ")
        forms = [original]
        if self.font and len(words) == 2 and all(words):
            # Rebuild both forms on a targeted retry, even if the first
            # rendering used a different number of lines.
            width = self.font.text_length(stop["name"], fontsize=original.size)
            rows = tuple((word, self.font.text_length(word, fontsize=original.size)) for word in words)
            forms = [
                replace(original, width=width, rows=(), stepped=False, centered_step=False),
                replace(original, width=max(w for _, w in rows), rows=rows, stepped=False, centered_step=False),
            ]
            # One additional form for refinement only. The lower word
            # stays at x, the shorter upper word ends .15 em farther right.
            if refine and rows[1][1] - rows[0][1] > .1:
                forms.append(replace(forms[-1], width=rows[1][1] + .15 * original.size, stepped=True))
        return forms

    def _pool(self, stop, original, mode, *, targeted=False):
        ranked = []
        for form in self._forms(stop, original):
            ranked.extend(self._positions(stop, form, mode, targeted=targeted))

        # Keep up to 48 distinct positions across both forms, then try
        # alternative attachment points on the near edges of this subset.
        choices = []
        for score, label in sorted(ranked, key=lambda pair: pair[0]):
            if all(label.rows != old.rows or hypot(label.x - old.x, label.y - old.y) > 8 for _, old in choices):
                choices.append((score, label))
                if len(choices) == POSITION_LIMIT:
                    break
        slides = []
        for _, label in choices:
            if label.leader:
                (x, y), (u, v) = label.leader
                half = label.half_height
                for sign in (-1, 1):
                    if abs(v - label.y) >= half - 1.01:
                        row = label.backings[0 if y < label.y else -1]
                        nx, ny = max(row[0] + label.pad, min(row[2] - label.pad, u + sign * 20)), v
                    else:
                        nx, ny = u, label.y + sign * (half - 1)
                    if hypot(nx - u, ny - v) >= 1 and hypot(nx - x, ny - y) <= 90:
                        slides.append(replace(label, leader=((x, y), (nx, ny))))
        if slides:
            choices.extend(self._rank(stop, self._leaders(stop, slides)))
            choices.sort(key=lambda pair: pair[0])
        return choices

    def _positions(self, stop, original, mode, *, targeted=False):
        from ..atlas import Label

        x, y = stop["point"]
        width, size = original.width, original.size
        w, h = self.frame
        half = original.half_height
        pad = original.pad
        # Scan more finely on a retry. Test footprints in bulk before
        # considering any leader geometry. All distances are in print points.
        reach, step = {"preferred": (90, 3), "alternates": (14, 1), "leaders": (90, 2), "refine": (40, 1),
                       "tighten": (min(int(size), TIGHTEN_RADIUS), 1)}[mode]

        # Align the text origin to print points. A finer grid close to
        # the anchor also finds tight gaps that fit a two-line name.
        def grid(radius, stride):
            return [
                (tx, top + half)
                for top in range(
                    max(2, int(y - radius - 2 * half)), min(int(h - 2 * half - 2) + 1, int(y + radius)), stride
                )
                for tx in range(
                    max(ceil(2 + pad), int(x - radius - width - pad)),
                    min(int(w - width - 2 - pad) + 1, int(x + radius + pad)),
                    stride,
                )
            ]

        if mode == "tighten":
            # Keep the same line breaks. At most 29 x 29 locations, each
            # with the nearest attachment and up to three alternatives.
            slots = [(original.x + dx, original.y + dy)
                     for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)
                     if 2 + pad <= original.x + dx <= w - width - 2 - pad
                     and 2 + half <= original.y + dy <= h - half - 2]
        elif mode == "refine" and original.staggered:
            # Probe between the original scan lines. Include the extra
            # half point in the frame test before checking the masks.
            slots = [(tx, ty + .5) for tx, ty in grid(60, 1) if ty + half + .5 <= h - 2]
        else:
            slots = grid(reach, step)
        if step > 1:
            slots.extend(grid(24 if original.rows else 15, 1))
        a, b, c, d = original.bounds
        if mode not in ("refine", "tighten") and not targeted and min(a, b, w - c, h - d) >= 2:
            slots.insert(0, (original.x, original.y))
        if not slots:
            return []
        full, free = self._fit(slots, original, y)
        ranked = []
        proposed = []
        for i in free.nonzero()[0]:
            tx, ty = slots[i]
            if targeted and hypot(tx - original.x, ty - original.y) < 4:
                continue
            u = max(tx, min(x, tx + width))
            v = max(ty - half + 1, min(y, ty + half - 1))
            stepped = not full[i]
            if stepped:
                # Clamp to the actual near row, never to its missing corner.
                if y < ty:
                    u = max(tx + width - original.rows[0][1], u)
                else:
                    u = min(tx + original.rows[1][1], u)
            length = hypot(u - x, v - y)
            if length <= 16 and not (targeted and mode == "leaders"):
                direct = Label(tx, ty, width, size=size, rows=original.rows, stepped=stepped)
                if direct.attached(stop, self.stops) and _distinct(direct, stop, self.stops):
                    ranked.append((length, direct))
                    continue
            if mode != "alternates" and 8 <= length <= 90:
                candidate = Label(tx, ty, width, ((x, y), (u, v)), size, original.rows, stepped)
                proposed.append(candidate)
                if mode == "tighten" and abs(y - ty) >= half:
                    # A diagonal into the near corner may graze another name.
                    a, _, b, _ = candidate.backings[0 if y < ty else -1]
                    for fraction in (.25, .5, .75):
                        tip = (a + pad + fraction * (b - a - 2 * pad), v)
                        if dist((x, y), tip) <= 90:
                            proposed.append(replace(candidate, leader=((x, y), tip)))
        if proposed:
            ranked.extend(self._leaders(stop, proposed))
        return self._rank(stop, ranked)

    def _fit(self, slots, label, anchor_y):
        """Try a full rectangle first, then trim the shorter row's outer corner."""
        width, half, pad = label.width, label.half_height, label.pad
        xs, ys = zip(*slots, strict=True)
        masks = shapely.box(
            [a - pad for a in xs], [b - half for b in ys], [a + width + pad for a in xs], [b + half for b in ys]
        )
        full = ~shapely.intersects(self.compact if label.rows else self.protected, masks)
        if not label.rows:
            return full, full

        # A stepped backing needs a measurable difference between widths,
        # and an anchor above or below it for a clear leading edge.
        first, last = (width for _, width in label.rows)
        if abs(first - last) <= .1:
            return full, full
        if label.staggered:
            # Its wider envelope must never be used as a solid background.
            full[:] = False
        possible = ~full & ~shapely.intersects(self.blocked, masks)
        idx = [i for i in possible.nonzero()[0] if abs(ys[i] - anchor_y) > half]
        free = full.copy()
        if idx:
            # Keep the original extra point at top and bottom. Both rows
            # meet at the same seam as their printed backgrounds.
            left = [xs[i] for i in idx]
            seam = [ys[i] for i in idx]
            top = shapely.box([a + width - first - pad for a in left], [b - half for b in seam],
                              [a + width + pad for a in left], seam)
            bottom = shapely.box([a - pad for a in left], seam, [a + last + pad for a in left],
                                 [b + half for b in seam])
            free[idx] = ~(shapely.intersects(self.compact, top) | shapely.intersects(self.compact, bottom))
        return full, free

    def _rank(self, stop, ranked):
        if not ranked:
            return []
        # Prefer an unbroken name. Even with a leader, a label centred
        # closer to the wrong stop is harder to trace at reduced size.
        x, y = stop["point"]
        others = [s["point"] for s in self.stops if s is not stop]
        for i, (score, label) in enumerate(ranked):
            if label.rows:
                score += 20
                if label.staggered:
                    score += 3
            if others and label.leader:
                cx, cy = label.x + label.width / 2, label.y
                nearest = min(hypot(cx - a, cy - b) for a, b in others)
                margin = nearest - hypot(cx - x, cy - y)
                score += 6 * max(0, label.size / 2 - margin)
                # Prefer a slight advantage at the nearest edge as well.
                # Cap the cost at the price of one word break.
                gap = _edge_advantage(label, (x, y), others)
                score += 10 * min(2, max(0, .25 - gap))
            ranked[i] = score, label
        return ranked

    def _leaders(self, stop, proposed):
        # Ignore the part under the 4 pt stop dot when checking for a trail
        # crossing. A leader may neither return over the trail nor clip a stop.
        blocked = shapely.union_all(
            [self.route, *(Point(s["point"]).buffer(6) for s in self.stops if s is not stop)]
        )
        shapely.prepare(blocked)
        lines = shapely.linestrings([label.leader for label in proposed])
        lengths = shapely.length(lines)
        coords = shapely.get_coordinates(lines).reshape(-1, 2, 2)
        coords[:, 0] += (coords[:, 1] - coords[:, 0]) * (4 / lengths[:, None])
        visible = shapely.linestrings(coords)
        good = ~shapely.intersects(blocked, visible) & ~shapely.intersects(self.leader_shore, lines)
        indices = good.nonzero()[0]
        if not len(indices):
            return []
        length = lengths[indices]
        # Charge each crossing and each point spent running along a feature.
        # Progressively discourage long leaders beyond half the 90 pt reach.
        live = visible[indices]
        crossings = shapely.get_num_coordinates(shapely.intersection(lines[indices], self.network))
        parallel = shapely.length(shapely.intersection(live, self.corridor))
        score = 18 + length + (length - 45).clip(min=0) ** 2 / 40 + crossings * 175 + parallel * 1.5
        return [(cost, proposed[i]) for i, cost in zip(indices, score, strict=True)]

    def _contacts(self, label):
        if not label.leader:
            return 0, 0
        line = LineString(label.leader)
        return tuple(
            int(shapely.get_num_geometries(line.intersection(layer))) if layer.intersects(line) else 0
            for layer in (self.roads, self.streams)
        )

    def _refine(self, best, choices):
        """Try fewer contacts by moving a crossed name and at most one blocker per option."""
        before = {key: self._contacts(label) for key, label in best.items()}
        if not any(sum(pair) for pair in before.values()):
            return best, False
        pools = {key: [(0, label)] for key, label in best.items()}
        # A separate bounded pass. Keep the complete first layout as a
        # zero-cost option for every name, including every fixed neighbor.
        checked_pairs = 0
        mobile = set()
        for stop in self.stops:
            key = stop["id"]
            if not sum(before[key]):
                continue
            ranked = choices[key].copy()
            for form in self._forms(stop, best[key], refine=True):
                ranked.extend(self._positions(stop, form, "refine"))
            ranked.sort(key=lambda pair: pair[0])
            for score, candidate in self._safe(stop, best[key], before[key], ranked, improve=True):
                checked_pairs += len(best) - 1
                if checked_pairs > PAIR_LIMIT:
                    return best, True
                blocked = [other for other, current in best.items()
                           if key != other and (candidate.conflicts(current) or _crowded(candidate, current))]
                if len(blocked) <= 1:
                    pools[key].append((score, candidate))
                    mobile.update(blocked)
        if all(len(pool) == 1 for pool in pools.values()):
            return best, False
        for stop in self.stops:
            key = stop["id"]
            if key in mobile:
                pools[key].extend(self._safe(stop, best[key], before[key], choices[key], improve=False))
            pools[key].sort(key=lambda pair: pair[0])
        revised, limited = _best(pools, checked_pairs=checked_pairs)
        if revised and sum(sum(self._contacts(l)) for l in revised.values()) < sum(sum(v) for v in before.values()):
            truncated = self._tighten(best, revised)
            compact_limited = self._compact(best, revised)
            return revised, limited or truncated or compact_limited
        return best, limited

    def _tighten(self, before, revised):
        """Recover length when moving a neighbor made its leader longer."""
        remaining = TIGHTEN_SLOT_LIMIT
        for stop in self.stops:
            key = stop["id"]
            moved = revised[key]
            if _length(moved) <= _length(before[key]):
                continue
            # Reserve the whole square before building any candidates.
            # Each grid slot can emit at most four leader attachments.
            remaining -= (2 * min(int(moved.size), TIGHTEN_RADIUS) + 1) ** 2
            if remaining < 0:
                return True
            hits = self._contacts(moved)
            others = [s["point"] for s in self.stops if s is not stop]
            limits = [min(MARGIN_EPSILON, m) for m in _margins(moved, stop["point"], others)]
            fixed = [label for k, label in revised.items() if k != key]
            ranked = self._positions(stop, moved, "tighten")
            for _, option in sorted(ranked, key=lambda pair: _length(pair[1])):
                if _length(option) >= _length(moved):
                    break
                if any(a > b for a, b in zip(self._contacts(option), hits, strict=True)):
                    continue
                margins = _margins(option, stop["point"], others)
                if _preserves_margins(margins, limits) and _clear_of(option, fixed):
                    revised[key] = option
                    break
        return False

    def _compact(self, before, revised):
        """Try bringing a displaced leader down beside a direct two-line name."""
        remaining = COMPACT_PAIR_LIMIT
        # Try the largest length increases first on dense sheets.
        def increase(stop):
            key = stop["id"]
            return _length(revised[key]) - _length(before[key])

        for stop in sorted(self.stops, key=increase, reverse=True):
            key = stop["id"]
            upper = revised[key]
            if not upper.stepped or upper.staggered:
                continue
            if increase(stop) <= 0:
                continue
            if stop["point"][1] <= upper.bounds[3] or any(self._contacts(upper)):
                continue
            others = [s["point"] for s in self.stops if s is not stop]
            limits = _compact_limits(before[key], upper, stop["point"], others)
            for neighbor in self.stops:
                other = neighbor["id"]
                lower = revised[other]
                if not _can_step_beside(upper, lower):
                    continue
                if not remaining:
                    return True
                remaining -= 1
                fixed = [l for k, l in revised.items() if k not in (key, other)]
                pair = self._compact_pair(stop, upper, neighbor, lower, fixed, limits)
                if pair:
                    revised[key], revised[other] = pair
                    break
        return False

    def _direct_fit(self, direct, neighbor, others):
        left, top, right, bottom = direct.bounds
        w, height = self.frame
        if min(left, top, w - right, height - bottom) < 2:
            return False
        if not direct.attached(neighbor, self.stops) or not _distinct(direct, neighbor, self.stops):
            return False
        if min(_margins(direct, neighbor["point"], others)) < MARGIN_EPSILON:
            return False
        dot = self.markers[neighbor["id"]]
        return any(dot.distance(shapely.box(*r)) <= 16 for r in direct.backings)

    def _corners(self, upper, neighbor, lower, fixed):
        """Find free space beside direct names within two points of their original positions."""
        others = [s["point"] for s in self.stops if s is not neighbor]
        wide = replace(lower, width=lower.width + min(6., lower.size / 2), stepped=True)
        h = upper.half_height
        slots = [(lower.x + i / 4, lower.y + j / 4)
                 for i in range(-8, 9) for j in range(-8, 9)]
        _, free = self._fit(slots, wide, neighbor["point"][1])
        windows = {}
        for index in free.nonzero()[0]:
            x, y = slots[index]
            direct = replace(wide, x=x, y=y)
            # A direct name has no leader to cross either network. _fit
            # checks the two actual backgrounds against both strokes.
            if not self._direct_fit(direct, neighbor, others) or not _clear_of(direct, fixed):
                continue
            # Snap vertically to quarter points at the corner. Keep 4 pt
            # horizontally and 1 pt vertically between actual backgrounds.
            # Reserve the two facing press borders even on a stepped pair.
            left = direct.backings[0][0] - 4 - self.pair_trim - MARGIN_EPSILON - upper.width - upper.pad
            top = floor(4 * (y - 2 * h - self.pair_trim)) / 4
            for dy in range(7):
                slot = (left, top + h - dy)
                if left - upper.pad >= 2 and top - dy >= 2:
                    windows.setdefault(slot, []).append(direct)
        return windows

    def _short_leaders(self, stop, upper, windows, limits):
        """Try four tips per location, requiring at least one em of savings."""
        h = upper.half_height
        slots = list(windows)
        _, free = self._fit(slots, upper, stop["point"][1])
        others = [s["point"] for s in self.stops if s is not stop]
        proposed = []
        for index in free.nonzero()[0]:
            x, y = slots[index]
            if y + h >= stop["point"][1]:
                continue
            label = replace(upper, x=x, y=y)
            # Center the shorter word when its own background still fits.
            # This can bring a row back towards its correct stop.
            if label.rows[0][1] < label.rows[1][1]:
                centered = replace(label, centered_step=True)
                if not self.compact.intersects(shapely.box(*centered.backings[0])):
                    label = centered
            trial = _margins(label, stop["point"], others)
            if not _preserves_margins(trial, limits):
                continue
            for fraction in (0., .25, .5, .6):
                tip = (x + fraction * label.rows[1][1], y + h - 1)
                if 8 <= dist(stop["point"], tip) <= dist(*upper.leader) - upper.size:
                    proposed.append(replace(label, leader=(stop["point"], tip)))
        return self._leaders(stop, proposed) if proposed else []

    def _compact_pair(self, stop, upper, neighbor, lower, fixed, limits):
        windows = self._corners(upper, neighbor, lower, fixed)
        if not windows:
            return None
        ranked = self._short_leaders(stop, upper, windows, limits)
        for _, label in sorted(ranked, key=lambda pair: pair[0]):
            if any(self._contacts(label)) or not _clear_of(label, fixed):
                continue
            for direct in windows[label.x, label.y]:
                if not (label.conflicts(direct) or _crowded(label, direct)):
                    return label, direct
        return None

    def _safe(self, stop, base, hits, options, *, improve):
        anchor = stop["point"]
        others = [s["point"] for s in self.stops if s is not stop]
        # Keep a rounding allowance on clear names. Limit further loss
        # on an already ambiguous name to one em.
        margins = _margins(base, anchor, others)
        limits = [MARGIN_EPSILON if m > -MARGIN_EPSILON else m - base.size for m in margins]
        accepted = []
        for score, label in options:
            if label == base:
                continue
            now = self._contacts(label)
            if any(n > old for n, old in zip(now, hits, strict=True)) or (improve and now == hits):
                continue
            trial = _margins(label, anchor, others)
            if not _preserves_margins(trial, limits):
                continue
            # Removing one contact outweighs moving every name. The
            # fractional costs together cannot outweigh one extra move.
            scale = len(self.stops) + 1
            cost = (sum(now) - sum(hits)) * scale + 1 + min(1, score / 1000) / scale
            if improve:
                if any(label.rows == old.rows and hypot(label.x - old.x, label.y - old.y) < 3 for old in accepted):
                    continue
                accepted.append(label)
            yield cost, label
            if len(accepted) == POSITION_LIMIT:
                break

    def layout(self, preferred, mode):
        choices = {s["id"]: self._pool(s, preferred[s["id"]], mode) for s in self.stops}
        best, limited = _best(choices)
        if best is None:
            self.fallbacks.append(f"{mode}:{'limited' if limited else 'no-fit'}:retained")
            return preferred
        if mode == "preferred":
            best, exhausted = self._refine(best, choices)
            limited |= exhausted
        if limited:
            self.fallbacks.append(f"{mode}:limited:best")
        return {key: best[key] for key in preferred}

    def reposition(self, stop, labels, action):
        key = stop["id"]
        for _, label in self._pool(stop, labels[key], action, targeted=True):
            if not any(label.conflicts(other) or _crowded(label, other) for k, other in labels.items() if k != key):
                labels[key] = label
                return
        self.fallbacks.append(f"{action}:no-target-fit:retained")
