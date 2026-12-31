"""Label the approved stop anchors without masking the stream network."""
from math import hypot

import shapely
from shapely.geometry import LineString, Point, box


def layout(stops, route, roads, font, placement, frame, streams, water, size):
    from ..atlas import Label, _candidates

    w, h = frame
    half = 8 * size / 11
    anchors = {s["id"]: Point(s["point"]) for s in stops}
    # Protect the full backing, including type padding. The extra clearance
    # includes the half stroke and space to see the blue line against land.
    protected = shapely.union_all([streams.buffer(1.6), route.buffer(1.5),
                                   *(p.buffer(6) for p in anchors.values())])
    shapely.prepare(protected)

    channel = streams.buffer(2)

    def options(stop):
        x, y = stop["point"]
        width = font.text_length(stop["name"], fontsize=size)
        others = [p for key, p in anchors.items() if key != stop["id"]]
        ranked = []

        def offer(label, bounds):
            if protected.intersects(bounds):
                return
            score = 50 * (roads.distance(bounds) < 1.5) + water.intersection(bounds).area / 2
            if label.leader:
                line = LineString(label.leader)
                if (line.length > 90 or line.crosses(route)
                        or any(line.distance(p) < 6 for p in others)):
                    return
                score += 15 + line.length + 2 * line.intersection(channel).length
                score += 12 * line.intersects(roads)
            else:
                distance = bounds.distance(anchors[stop["id"]])
                if any(bounds.distance(p) < distance + 2 for p in others):
                    return
                score += distance
            ranked.append((score, label))

        for label in _candidates(stop, width, stops, route, "alternates", frame, size):
            offer(label, box(*label.bounds))
        # Scan a bounded neighbourhood. A label can fit between meanders
        # with very little spare space on either side.
        for top in range(max(3, int(y-90-2*half)), min(int(h-2*half-2), int(y+90)), 2):
            for left in range(max(3, int(x-94-width)), min(int(w-width-6), int(x+90)), 2):
                tx, ty = left + 2, top + half
                end = (max(tx, min(tx+width, x)), max(top, min(top+2*half, y)))
                length = hypot(end[0]-x, end[1]-y)
                if not 8 <= length <= 90:
                    continue
                start = (x+4*(end[0]-x)/length, y+4*(end[1]-y)/length)
                label = Label(tx, ty, width, (start, end), size)
                bounds = box(*label.bounds)
                if placement == "crossing_clearance" and length <= 13:
                    # Direct candidates still have to be nearer their own stop.
                    offer(Label(tx, ty, width, size=size), bounds)
                else:
                    offer(label, bounds)
        # Retain spatially different alternatives for backtracking.
        selected = []
        for _, label in sorted(ranked, key=lambda item: item[0]):
            if all(hypot(label.x-old.x, label.y-old.y) > 6 for old in selected):
                selected.append(label)
                if len(selected) == 48:
                    break
        return selected

    choices = {stop["id"]: options(stop) for stop in stops}
    order = sorted(choices, key=lambda key: len(choices[key]))
    chosen = {}
    budget = 5000

    def search(index):
        nonlocal budget
        if index == len(order):
            return True
        key = order[index]
        for label in choices[key]:
            if budget <= 0:
                return False
            budget -= 1
            if any(label.conflicts(other) for other in chosen.values()):
                continue
            chosen[key] = label
            if search(index+1):
                return True
            del chosen[key]
        return False

    if not search(0):
        raise ValueError("No stream-clear label plan within the search budget")
    return chosen
