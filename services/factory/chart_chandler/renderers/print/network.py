"""Opt-in planned lettering for a sheet with both roads and streams."""

from dataclasses import replace
from functools import cache, lru_cache
from math import ceil, hypot

import shapely
from shapely.geometry import Point

from .clearance import Clearance

VISIT_LIMIT = 5000
PAIR_LIMIT = 2_500_000
POSITION_LIMIT = 48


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


def _best(choices):
    """Bounded branch and bound. Keep the best complete layout found."""
    remaining = VISIT_LIMIT
    pairs = PAIR_LIMIT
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
    def __init__(self, stops, frame, route, roads, streams, water, *, font=None):
        self.font = font
        super().__init__(stops, frame, route, roads, streams, water)
        # Protect the complete backing, even outside the visible glyphs.
        # Wrapped names keep the same road margin and allow a tighter
        # stream gap of .70 pt beyond the .55 pt half-stroke.
        self.network = shapely.union_all([roads, streams])
        # Keep a dry gap even after coordinate rounding. Leaders have a
        # 2.25 pt casing, including the caps at both ends.
        shore = water.buffer(.15)
        self.protected = shapely.union_all([self.blocked, shore, self.network.buffer(1.6)])
        self.compact = shapely.union_all([self.blocked, shore, roads.buffer(1.6), streams.buffer(1.25)])
        self.leader_shore = water.buffer(1.125 + .2)
        self.corridor = self.network.buffer(3)
        for layer in (self.protected, self.compact, self.network, self.corridor, self.leader_shore):
            shapely.prepare(layer)

    def _pool(self, stop, original, mode, *, targeted=False):
        """Consider one and two lines within a shared budget for the stop."""
        words = stop.get("name", "").split(" ")
        forms = [original]
        if self.font and len(words) == 2 and all(words):
            # Rebuild both forms on a targeted retry, even if the first
            # rendering used a different number of lines.
            width = self.font.text_length(stop["name"], fontsize=original.size)
            rows = tuple((word, self.font.text_length(word, fontsize=original.size)) for word in words)
            forms = [
                replace(original, width=width, rows=(), stepped=False),
                replace(original, width=max(w for _, w in rows), rows=rows, stepped=False),
            ]
        ranked = []
        for form in forms:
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
        reach, step = {"preferred": (90, 3), "alternates": (14, 1), "leaders": (90, 2)}[mode]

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

        slots = grid(reach, step)
        if step > 1:
            slots.extend(grid(24 if original.rows else 15, 1))
        a, b, c, d = original.bounds
        if not targeted and min(a, b, w - c, h - d) >= 2:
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
                proposed.append(Label(tx, ty, width, ((x, y), (u, v)), size, original.rows, stepped))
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

    def layout(self, preferred, mode):
        choices = {s["id"]: self._pool(s, preferred[s["id"]], mode) for s in self.stops}
        best, limited = _best(choices)
        if best is None:
            self.fallbacks.append(f"{mode}:{'limited' if limited else 'no-fit'}:retained")
            return preferred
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
