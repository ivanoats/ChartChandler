"""Opt-in planned print lettering. Protect streams under the whole backing."""
from math import hypot

import shapely
from shapely.geometry import LineString, Point, box


class Clearance:
    def __init__(self, stops, frame, route, roads, streams, water, *, press=False):
        self.stops, self.frame = stops, frame
        self.fallbacks = []
        self.route, self.roads, self.water = route, roads, water
        self.markers = {s["id"]: Point(s["point"]) for s in stops}
        # The trail casing extends 2.25 pt from centre and the stream stroke
        # extends .55 pt. Leave an extra point around the blue line.
        # The widest press surround is 6 pt. A framed backing can add
        # .225 pt to either edge of the name.
        trail = route.buffer(3.3 if press else 2.5)
        self.blocked = shapely.union_all([trail, *(p.buffer(6) for p in self.markers.values())])
        self.channel = streams.buffer(1.6)
        for layer in (self.blocked, self.channel):
            shapely.prepare(layer)

    def _options(self, stop, original, mode, *, targeted=False):
        from ..atlas import Label, _candidates

        key = stop["id"]
        x, y = stop["point"]
        width, size = original.width, original.size
        w, h = self.frame
        half = size * 8 / 11
        others = [p for k, p in self.markers.items() if k != key]
        halo = self.markers[key].buffer(5)
        ranked = []

        def offer(label, bounds):
            if targeted and (bool(label.leader) != (mode == "leaders")
                             or hypot(label.x-original.x, label.y-original.y) < 4):
                return
            if self.blocked.intersects(bounds) or not label.attached(stop, self.stops):
                return
            distance = bounds.distance(self.markers[key])
            if not label.leader and distance > 14:
                return
            if label.leader:
                line = LineString(label.leader)
                if (line.length > 90 or line.difference(halo).intersects(self.route)
                        or any(line.distance(p) < 6 for p in others)):
                    return
                distance = 18 + line.length + line.intersection(self.channel).length * 3
                distance += 12 * line.intersects(self.roads)
            # Direct, short and established positions rank first. Never trade a
            # hidden section of stream for a cheaper visual disturbance.
            loss = self.channel.intersection(bounds).area if self.channel.intersects(bounds) else 0
            score = distance + 32 * (self.roads.distance(bounds) < 1.5) + self.water.intersection(bounds).area / 5
            ranked.append(((loss, label != original, score), label))

        a, b, c, d = original.bounds
        if not targeted and min(a, b, w-c, h-d) >= 2:
            offer(original, box(a, b, c, d))
        for label in _candidates(stop, width, self.stops, self.route, "alternates", self.frame, size, extended=True):
            offer(label, box(*label.bounds))
        # A stop at a bend can require a small lateral slide between stream
        # meanders. Scan a finite grid, rejecting occupied rectangles in bulk.
        reach = 14 if mode == "alternates" else 90
        step = {"preferred": 4, "alternates": 2, "leaders": 3}[mode]
        slots = [(left+2, top+half)
                 for top in range(max(3, int(y-reach-2*half)), min(int(h-2*half-2), int(y+reach)), step)
                 for left in range(max(3, int(x-reach-4-width)), min(int(w-width-6), int(x+reach)), step)]
        if slots:
            xs, ys = zip(*slots, strict=True)
            masks = shapely.box([a-2 for a in xs], [b-half for b in ys],
                                [a+width+2 for a in xs], [b+half for b in ys])
            free = ~(shapely.intersects(self.blocked, masks) | shapely.intersects(self.channel, masks))
            for i in free.nonzero()[0]:
                tx, ty = slots[i]
                end = (max(tx, min(x, tx+width)), max(ty-half+1, min(y, ty+half-1)))
                length = hypot(end[0]-x, end[1]-y)
                if length <= 14 and not (targeted and mode == "leaders"):
                    offer(Label(tx, ty, width, size=size), masks[i])
                if mode != "alternates" and 8 <= length <= reach:
                    offer(Label(tx, ty, width, ((x, y), end), size), masks[i])
        # Retain spatially distinct alternatives for backtracking.
        selected = []
        for rank, label in sorted(ranked, key=lambda item: item[0]):
            if all(hypot(label.x-old.x, label.y-old.y) > 5 for _, old in selected):
                selected.append((rank[0], label))
                if len(selected) == 48:
                    break
        return selected

    def layout(self, preferred, mode):
        # Rebuild the same first pass on repair. A direct-only retry may
        # retain existing leaders but must not invent new ones.
        initial = self._solve(preferred, "preferred")
        if mode == "preferred":
            return initial
        return self._solve(initial, mode)

    def _solve(self, preferred, mode):
        choices = {s["id"]: self._options(s, preferred[s["id"]], mode) for s in self.stops}
        # Tightest stop first, deterministic ties in route order. Only retry
        # with partial obstruction when the fully clear search cannot fit.
        limited = False
        for strict in (True, False):
            offers = {key: [label for loss, label in pool if not strict or not loss]
                      for key, pool in choices.items()}
            if not all(offers.values()):
                continue
            order = sorted(offers, key=lambda key: len(offers[key]))
            chosen = {}
            remaining = 5000

            def search(i):
                nonlocal remaining, limited
                if i == len(order):
                    return True
                key = order[i]
                for label in offers[key]:
                    if remaining <= 0:
                        limited = True
                        break
                    remaining -= 1
                    if any(label.conflicts(other) for other in chosen.values()):
                        continue
                    chosen[key] = label
                    if search(i+1):
                        return True
                    del chosen[key]
                return False

            if search(0):
                if not strict:
                    reason = "limited" if limited else "no-clear-fit"
                    self.fallbacks.append(f"{mode}:{reason}:relaxed")
                return {k: chosen[k] for k in preferred}
        reason = "limited" if limited else "no-fit"
        self.fallbacks.append(f"{mode}:{reason}:retained")
        # Preserve every stop for the independent collision and attachment checks.
        return preferred

    def reposition(self, stop, labels, action):
        key = stop["id"]
        original = labels[key]
        for loss, label in self._options(stop, original, action, targeted=True):
            if not loss and all(not label.conflicts(other) for k, other in labels.items() if k != key):
                labels[key] = label
                return
        self.fallbacks.append(f"{action}:no-target-fit:retained")
