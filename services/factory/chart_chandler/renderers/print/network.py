"""Opt-in planned lettering for a sheet with both roads and streams."""

from dataclasses import replace
from functools import cache, lru_cache
from math import hypot

import shapely
from shapely.geometry import Point

from .clearance import Clearance

VISIT_LIMIT = 5000


def _best(choices):
    """Bounded branch and bound. Keep the best complete layout found."""
    remaining = VISIT_LIMIT
    limited = False
    best, total, chosen = None, float("inf"), {}

    @cache
    def envelope(label):
        a, b, c, d = label.bounds
        if label.leader:
            x, y = label.leader[0]
            return min(a, x), min(b, y), max(c, x), max(d, y)
        return a, b, c, d

    @lru_cache(maxsize=32768)
    def conflict(a, b):
        # Most candidate pairs are far apart. Only build line geometry
        # when their envelopes, including inter-label spacing, could touch.
        x0, y0, x1, y1 = envelope(a)
        xx0, yy0, xx1, yy1 = envelope(b)
        if x0 > xx1 + 4 or xx0 > x1 + 4 or y0 > yy1 + 1 or yy0 > y1 + 1:
            return False
        return a.conflicts(b)

    def search(pools, cost):
        nonlocal remaining, limited, best, total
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
                    rest[k] = [item for item in pool if not conflict(label, item[1])]
                    if not rest[k]:
                        break
            else:
                chosen[key] = label
                search(rest, cost + score)
                del chosen[key]

    if all(choices.values()):
        search(choices, 0.0)
    return best, limited


class NetworkClearance(Clearance):
    def __init__(self, stops, frame, route, roads, streams, water):
        super().__init__(stops, frame, route, roads, streams, water)
        # Protect the complete backing, even outside the visible glyphs.
        # The 2.3 pt road casing and 1.1 pt streams both fit in this band.
        self.network = shapely.union_all([roads, streams])
        self.protected = shapely.union_all([self.blocked, self.network.buffer(1.6)])
        self.corridor = self.network.buffer(3)
        for layer in (self.protected, self.network, self.corridor):
            shapely.prepare(layer)

    def _pool(self, stop, original, mode, *, targeted=False):
        from ..atlas import Label

        x, y = stop["point"]
        width, size = original.width, original.size
        w, h = self.frame
        half = size * 8 / 11
        # Scan more finely on a retry. Test footprints in bulk before
        # considering any leader geometry. All distances are in print points.
        reach, step = {"preferred": (90, 3), "alternates": (14, 1), "leaders": (90, 2)}[mode]
        slots = [
            (left + 2, top + half)
            for top in range(
                max(2, int(y - reach - 2 * half)), min(int(h - 2 * half - 2) + 1, int(y + reach)), step
            )
            for left in range(
                max(2, int(x - reach - 4 - width)), min(int(w - width - 6) + 1, int(x + reach)), step
            )
        ]
        if step > 1:
            slots.extend(
                (left + 2, top + half)
                for top in range(max(2, int(y - 15 - 2 * half)), min(int(h - 2 * half - 2) + 1, int(y + 15)))
                for left in range(max(2, int(x - 15 - 4 - width)), min(int(w - width - 6) + 1, int(x + 15)))
            )
        a, b, c, d = original.bounds
        if not targeted and min(a, b, w - c, h - d) >= 2:
            slots.insert(0, (original.x, original.y))
        if not slots:
            return []
        xs, ys = zip(*slots, strict=True)
        masks = shapely.box(
            [a - 2 for a in xs], [b - half for b in ys], [a + width + 2 for a in xs], [b + half for b in ys]
        )
        free = ~shapely.intersects(self.protected, masks)
        ranked = []
        proposed = []
        for i in free.nonzero()[0]:
            tx, ty = slots[i]
            if targeted and hypot(tx - original.x, ty - original.y) < 4:
                continue
            u = max(tx, min(x, tx + width))
            v = max(ty - half + 1, min(y, ty + half - 1))
            length = hypot(u - x, v - y)
            if length <= 16 and not (targeted and mode == "leaders"):
                direct = Label(tx, ty, width, size=size)
                if direct.attached(stop, self.stops):
                    ranked.append((length, direct))
                    continue
            if mode != "alternates" and 8 <= length <= 90:
                proposed.append(Label(tx, ty, width, ((x, y), (u, v)), size))
        if proposed:
            ranked.extend(self._leaders(stop, proposed))
        if not ranked:
            return []
        # Discourage backings over open water. The road and stream buffers
        # were excluded above, regardless of the score.
        boxes = shapely.box(*zip(*(label.bounds for _, label in ranked), strict=True))
        covered = shapely.intersects(boxes, self.water)
        for i, area in zip(
            covered.nonzero()[0], shapely.area(shapely.intersection(boxes[covered], self.water)), strict=True
        ):
            score, label = ranked[i]
            ranked[i] = score + area / 12, label
        # Keep alternatives spread out for backtracking, including room for
        # adjacent names that may need the same local gap.
        choices = []
        for score, label in sorted(ranked, key=lambda pair: pair[0]):
            if all(hypot(label.x - old.x, label.y - old.y) > 8 for _, old in choices):
                choices.append((score, label))
                if len(choices) == 48:
                    break
        if proposed:
            # Shift attachment along the near edge to give the leader a chance
            # to avoid neighbouring names or cross a line more directly.
            slides = []
            for _, label in choices:
                if label.leader:
                    (x, y), (u, v) = label.leader
                    for sign in (-1, 1):
                        if abs(v - label.y) >= half - 1.01:
                            nx, ny = max(label.x, min(label.x + width, u + sign * 20)), v
                        else:
                            nx, ny = u, label.y + sign * (half - 1)
                        if hypot(nx - u, ny - v) >= 4 and hypot(nx - x, ny - y) <= 90:
                            slides.append(replace(label, leader=((x, y), (nx, ny))))
            if slides:
                for score, label in self._leaders(stop, slides):
                    choices.append((score + self.water.intersection(shapely.box(*label.bounds)).area / 12, label))
                choices.sort(key=lambda pair: pair[0])
        return choices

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
        good = ~shapely.intersects(blocked, visible)
        indices = good.nonzero()[0]
        if not len(indices):
            return []
        length = lengths[indices]
        # Charge each crossing and each point spent running along a feature.
        # Progressively discourage long leaders beyond half the 90 pt reach.
        live = visible[indices]
        crossings = shapely.get_num_coordinates(shapely.intersection(lines[indices], self.network))
        parallel = shapely.length(shapely.intersection(live, self.corridor))
        score = 18 + length + (length - 45).clip(min=0) ** 2 / 40 + crossings * 34 + parallel * 1.5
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
            if all(not label.conflicts(other) for k, other in labels.items() if k != key):
                labels[key] = label
                return
        self.fallbacks.append(f"{action}:no-target-fit:retained")
