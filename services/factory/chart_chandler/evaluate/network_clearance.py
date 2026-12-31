"""Measure printed stop labels and leaders against independently projected linework."""
from itertools import combinations, pairwise
import math

from shapely import LineString, Point, box, get_parts, union_all

from .atlas import require


# Include the full painted road casing, not just its 1.5 pt interior.
HALF_WIDTH = {"road": 1.15, "stream": .55}


def _parallel(leader, network):
    """Length within 3 pt of a segment running within 15° of either direction."""
    (x, y), (u, v) = leader.coords
    minimum = math.cos(math.radians(15)) * leader.length
    strips = []
    for path in get_parts(network):
        for (a, b), (c, d) in pairwise(path.coords):
            length = math.hypot(c-a, d-b)
            if length and abs((u-x)*(c-a) + (v-y)*(d-b)) >= minimum * length:
                segment = LineString([(a, b), (c, d)])
                if segment.distance(leader) <= 3:
                    strips.append(segment.buffer(3, cap_style="flat"))
    return strips


def measure(sheet, control):
    """Per-sheet diagnostics in PDF points. Count a shared junction only once per network.

    Crossings use centerlines, including touches and coincident runs beneath
    the stop dot. A leader can meet one network several times. Parallel length counts
    the union of close runs so a shared channel cannot double the estimate.
    """
    leaders = [LineString(points) for points in sheet["leaders"]]
    for leader in leaders:
        require(len(leader.coords) == 2 and leader.length > 0, "Unmeasurable leader")
    lengths = [line.length for line in leaders]
    labels = [box(*label["box"]) for label in sheet["labels"]]
    result = dict(page=sheet["page"], labels=len(labels), leaders=len(leaders),
                  leader_total_pt=sum(lengths, 0.), leader_max_pt=max(lengths, default=0.))
    close = [[] for _ in leaders]
    for kind, radius in HALF_WIDTH.items():
        network = union_all([line for role, line in control["objects"].values() if role == kind])
        result[kind+"_hits"] = sum(rect.intersects(network) for rect in labels)
        if "backings" in sheet:
            result[kind+"_backings"] = sum(box(*r).distance(network) <= radius for r in sheet["backings"])
        count = affected = visible = 0
        for leader, strips in zip(leaders, close, strict=True):
            intersections = [part for part in get_parts(leader.intersection(network)) if not part.is_empty]
            count += len(intersections)
            affected += bool(intersections)
            visible += sum(any(math.dist(xy, leader.coords[0]) > 4 for xy in p.coords) for p in intersections)
            strips.extend(_parallel(leader, network))
        result[kind+"_crossings"] = count
        result[kind+"_leaders"] = affected
        result[kind+"_outside_dot"] = visible
    result["parallel_pt"] = sum((line.intersection(union_all(strips)).length
                                 for line, strips in zip(leaders, close, strict=True) if strips), 0.)
    return result


def _backgrounds(sheet):
    """Match by painted extents. Rectangle order alone cannot establish association."""
    masks = {}
    remaining = list(sheet["backings"])
    for label in sheet["labels"]:
        x, y, u, v = label["box"]
        matches = [r for r in remaining
                   if abs(x-r[0]-2) < .05 and abs(r[2]-u-2) < .05
                   and abs((y+v-r[1]-r[3])/2) < .05
                   and abs(r[3]-r[1]-(16*label["size"]/11-2)) < .05]
        require(len(matches) == 1, f"Missing or ambiguous label background for {label['name']}")
        remaining.remove(matches[0])
        masks[label["name"]] = box(*matches[0])
    require(not remaining, "Unexpected label background")
    return masks


def inspect(sheet, control, anchors):
    """Report measurable placement defects only after verifying the printed backgrounds."""
    masks = _backgrounds(sheet)
    page = sheet["page"]
    issues = []
    for kind, radius in HALF_WIDTH.items():
        # Also inspect the actual strokes. A displacement allowed by the
        # registration tolerance must not erase the gap next to a name.
        paths = [line for role, line in control["objects"].values() if role == kind]
        paths.extend(LineString(coords) for coords in sheet["layers"].get(kind, []))
        for name, mask in masks.items():
            if any(mask.distance(path) <= radius for path in paths):
                issues.append(f"Page {page}: {name} covers a {kind}")

    leaders = [LineString(points) for points in sheet["leaders"]]
    linked = set()
    for line in leaders:
        start, end = line.coords
        matches = [label for label, xy in anchors.items() if math.dist(start, xy) <= .1]
        require(len(matches) == 1 and matches[0] not in linked, f"Page {page}: unbound or duplicate leader")
        name = matches[0]
        linked.add(name)
        require(masks[name].distance(Point(end)) < .05, f"Leader misses background of {name}")
        if line.length > 90.01:
            issues.append(f"Page {page}: {name} leader longer than 90 pt")
        if any(k != name and (line.intersects(masks[k]) or line.distance(Point(xy)) < 5.2)
               for k, xy in anchors.items()):
            issues.append(f"Page {page}: {name} leader crosses another stop or name")
        visible = line.difference(Point(start).buffer(4.1))
        if any(visible.intersects(route) for kind, route in control["objects"].values() if kind == "route"):
            issues.append(f"Page {page}: {name} leader crosses trail")
    for name, xy in anchors.items():
        if name not in linked and masks[name].distance(Point(xy)) > 16.1:
            issues.append(f"Page {page}: {name} needs a leader")
    if any(a.intersects(b) for a, b in combinations(leaders, 2)):
        issues.append(f"Page {page}: leaders cross")
    m = measure(sheet, control)
    unit = "leader" if m["leaders"] == 1 else "leaders"
    return (f"Page {page} has {m['leaders']} {unit}, {m['leader_total_pt']:.1f} pt total, "
            f"{m['leader_max_pt']:.1f} pt longest, {m['road_crossings']} road and "
            f"{m['stream_crossings']} stream centerline contacts, {m['parallel_pt']:.1f} pt near-parallel."), issues
