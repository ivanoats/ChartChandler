"""Stop lettering by bounded horizontal beam search in page points."""
from dataclasses import dataclass
from functools import lru_cache
from heapq import nsmallest
from math import hypot, isfinite

from shapely.geometry import LineString, Point, box


@dataclass(frozen=True, slots=True)
class Caption:
    x: float
    baseline: float
    width: float
    size: int
    bounds: tuple
    leader: tuple


def _slots(point, width, size, mode):
    """Slide an attachment along the upper or lower edge of the nameplate."""
    x, y = point
    w, h = width + 4, size * 1.5

    def make(left, top, leader=()):
        return Caption(left + 2, top + h/2 + size*.34, width, size,
                       (left, top, left+w, top+h), leader)

    for sign in (-1, 1):
        for flank in (-1, 1):
            for gap in (10, 17):
                yield make(x + 6 if flank > 0 else x - w - 6, y + sign*(gap + h/2) - h/2)
        for shift in (0, .35, -.35, .62, -.62):
            yield make(x + (shift-.5)*w, y + sign*(8 + h/2) - h/2)
        yield make(x+9 if sign > 0 else x-9-w, y - h/2)
        for shift in (0, .2, -.2, .5, -.5):
            yield make(x + (shift-.5)*w, y + sign*(12 + h/2) - h/2)
        for offset in (-h*.6, h*.6):
            yield make(x+9 if sign > 0 else x-9-w, y - h/2 + offset)
        for shift in (0, .45, -.45):
            yield make(x + (shift-.5)*w, y + sign*(15 + h/2) - h/2)
        if mode != "preferred":
            for shift in (.25, -.25, .56, -.56):
                yield make(x + (shift-.5)*w, y + sign*(16 + h/2) - h/2)
        if mode == "leaders":
            for reach in (19, 31, 48):
                edge = y + sign*reach
                for slope in (0, -.65, .65, -1.25, 1.25):
                    anchor = x + slope*reach
                    # Extend to the actual backing, inset 1 pt within its bounds.
                    line = (point, (anchor, edge + sign))
                    yield make(anchor - w/2, edge if sign > 0 else edge-h, line)


def _advantage(label, origin, others):
    # All registered faces fit between these two vertical text boxes.
    # Allow for rounding in the PDF positions and character advances.
    left, right = label.x, label.x + label.width

    def gap(point, ascent, descent):
        px, py = point
        dx = max(left - px, 0, px - right)
        dy = max(label.baseline - ascent*label.size - py, 0,
                 py - label.baseline - descent*label.size)
        return hypot(dx, dy)

    # A point above the label measures to its top, one below measures
    # to the bottom. Compare both symbols against the same edge metrics.
    smallest = float("inf")
    for ascent, descent in ((.78, .20), (.95, .23), (.78, .23), (.95, .20)):
        own = gap(origin, ascent, descent)
        for other in others:
            smallest = min(smallest, gap(other, ascent, descent) - own)
            if smallest < .60:
                return smallest
    return smallest


def _cost(label, key, points, frame, route, roads, streams, water, coords):
    """Protect the route and penalize hiding a crossing or nearby reference."""
    a, b, c, d = label.bounds
    if min(a, b, frame[0]-c, frame[1]-d) < 2.5:
        return None
    rect = box(a, b, c, d)
    origin = points[key]
    distance = rect.distance(origin)
    others = [p for k, p in points.items() if k != key]
    nearest = min((rect.distance(p) for p in others), default=float("inf"))
    if nearest < 6:
        return None
    if label.leader:
        line = LineString(label.leader)
        if any(line.distance(p) < 6 for p in others):
            return None
        if line.difference(origin.buffer(5)).intersects(route):
            return None
        cost = 16 + line.length*.55
    else:
        margin = _advantage(label, coords[key], [xy for i, xy in coords.items() if i != key])
        if margin < .60:
            return None
        cost = distance
        if margin < 2.10:
            # Reserve tight associations for stops without a clearer option.
            cost += 1000 + 100 * (2.10 - margin)
    clearance = rect.distance(route)
    cost += 4 * max(0, 4 - clearance)
    if clearance < 3:
        return None
    for line in (roads, streams):
        if line is not None and not line.is_empty and line.distance(rect) < 2:
            cost += 16 + 2 * rect.intersection(line).length
    if water is not None and rect.intersects(water):
        cost += rect.intersection(water).area / 12
    return cost + .12*abs(origin.x - (a+c)/2) + (.5 if b > origin.y else 0)


def _collision(first, second):
    a, b, c, d = first.bounds
    e, f, g, h = second.bounds
    if not (c+3 < e or g+3 < a or d+1 < f or h+1 < b):
        return True
    if first.leader and LineString(first.leader).intersects(box(*second.bounds)):
        return True
    if second.leader and LineString(second.leader).intersects(box(*first.bounds)):
        return True
    return bool(first.leader and second.leader and
                LineString(first.leader).intersects(LineString(second.leader)))


def layout(stops, route, roads, font, placement, frame, streams, water, size):
    """Keep several partial maps in play, including the least costly unresolved one."""
    if placement not in ("preferred", "alternates", "leaders"):
        raise ValueError("Unknown compositor strategy")
    coords = {s["id"]: tuple(s["point"]) for s in stops}
    points = {k: Point(xy) for k, xy in coords.items()}
    if len(points) != len(stops):
        raise ValueError("Repeated stop identifier")
    order = sorted(stops, key=lambda s: (*s["point"], s["id"]))
    # Sheet-local memoization keeps the geometry work independent of beam width.
    conflict = lru_cache(maxsize=16384)(_collision)
    beam = [(0, 0., ())]
    for stop in order:
        key = stop["id"]
        width = font.text_length(stop["name"], fontsize=size)
        if not isfinite(width) or width <= 0:
            raise ValueError("Unmeasurable stop name")
        choices = []
        for label in _slots(tuple(stop["point"]), width, size, placement):
            cost = _cost(label, key, points, frame, route, roads, streams, water, coords)
            if cost is not None:
                choices.append((cost, label))
        if any(cost < 1000 for cost, _ in choices):
            choices = [(cost, label) for cost, label in choices if cost < 1000]
        if not choices and placement != "leaders":
            # In a tight cluster a direct name can imply a different stop.
            # Require an explicit connector when no direct slot is safe.
            for label in _slots(tuple(stop["point"]), width, size, "leaders"):
                if label.leader:
                    cost = _cost(label, key, points, frame, route, roads, streams, water, coords)
                    if cost is not None:
                        choices.append((cost, label))
        if not choices:
            raise ValueError(f"No safe {placement} position for stop {key}")

        expanded = ((faults + sum(conflict(label, prior) for prior in chosen),
                     score + cost, chosen + (label,))
                    for faults, score, chosen in beam for cost, label in choices)
        beam = nsmallest(24, expanded, key=lambda state: state[:2])
    return {s["id"]: label for s, label in zip(order, beam[0][2], strict=True)}


def reposition(key, action, labels, stops, frame, route, roads, streams, water):
    """Search the compositor's own slots while holding every other name fixed."""
    coords = {s["id"]: tuple(s["point"]) for s in stops}
    points = {k: Point(xy) for k, xy in coords.items()}
    old = labels[key]
    best, lowest = old, float("inf")
    for label in _slots(coords[key], old.width, old.size, action):
        if bool(label.leader) != (action == "leaders"):
            continue
        if hypot(label.x - old.x, label.baseline - old.baseline) < 4:
            continue
        cost = _cost(label, key, points, frame, route, roads, streams, water, coords)
        if cost is None or cost >= lowest:
            continue
        if any(_collision(label, other) for k, other in labels.items() if k != key):
            continue
        best, lowest = label, cost
    return best
