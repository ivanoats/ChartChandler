"""Measure printed stop labels and leaders against independently projected linework."""
from itertools import combinations, pairwise
import math

from shapely import LineString, Point, box, get_parts, union_all

from .atlas import registered_stops, require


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


def group_lines(sheet, version, size, ink):
    """Reconstruct a word break only inside one double-height printed background.

    Preserve distinct neighbouring names, including failed overlapping layouts.
    registered_stops checks the joined words against the names for this sheet.
    """
    step, pad = 1.15 * size, .05 * size
    height = 16 * size / 11 - 2 + step
    labels = sheet["labels"]
    merged = {}
    used = set()
    for x, y, u, v in sheet["backings"]:
        if abs(v - y - height) >= .05:
            continue
        require(version == "2", "Unexpected two-line name in earlier placement")
        baseline = (v+y) / 2 + 3.8 * size / 11
        indexes = []
        for target in (baseline-step/2, baseline+step/2):
            candidates = [i for i, row in enumerate(labels)
                          if abs(row["baseline"]-target) < .05
                          and abs((row["box"][0]+row["box"][2]-x-u)/2) < .05]
            require(len(candidates) == 1 and candidates[0] not in used,
                    "Missing or ambiguous centered line in label background")
            i = candidates[0]
            row = labels[i]
            require(row["font"] == "LiberationSans-Bold" and row["color"] == ink and abs(row["size"]-size) < .05,
                    "Changed two-line stop typography")
            indexes.append(i)
            used.add(i)
        first, last = (labels[i] for i in indexes)
        name = first["name"] + " " + last["name"]
        require(len(name.split()) == 2, "Expected two words in wrapped stop name")
        a, b = first["box"], last["box"]
        require(abs(last["baseline"]-first["baseline"]-step) < .05 and abs((a[0]+a[2]-b[0]-b[2])/2) < .05,
                "Changed stop line spacing or alignment")
        require(a[3] < b[1] and abs(min(a[0], b[0])-x-pad) < .05 and abs(u-max(a[2], b[2])-pad) < .05,
                "Overlapping lines or wrong label background width")
        merged[indexes[0]] = dict(name=name, size=first["size"], color=first["color"], lines=2,
                                  rows=(first, last),
                                  box=(min(a[0], b[0]), a[1], max(a[2], b[2]), b[3]))
    sheet["labels"] = [merged.get(i, row) for i, row in enumerate(labels) if i not in used or i in merged]


def _links(sheet, masks, anchors):
    links = {}
    for coords in sheet["leaders"]:
        line = LineString(coords)
        require(len(line.coords) == 2 and line.length > 0, "Unmeasurable leader")
        start, end = line.coords
        matches = [label for label, xy in anchors.items() if math.dist(start, xy) <= .1]
        require(len(matches) == 1 and matches[0] not in links, f"Page {sheet['page']}: unbound or duplicate leader")
        name = matches[0]
        require(masks[name].distance(Point(end)) < .05, f"Leader misses background of {name}")
        links[name] = line
    return links


def _crossings(leader, network):
    parts = [part for part in get_parts(leader.intersection(network)) if not part.is_empty]
    return len(parts), sum(any(math.dist(xy, leader.coords[0]) > 4 for xy in p.coords) for p in parts)


def _stacked(a, b):
    x, y, u, v = a["box"]
    left, top, right, bottom = b["box"]
    return (min(u, right) - max(x, left) >= .5 * min(u-x, right-left)
            and max(top-v, y-bottom) < .75 * min(a["size"], b["size"]))


def _association_issues(sheet, anchors, linked):
    """V2 can retain old positions on exhaustion. Check the PDF regardless of how the search ended."""
    labels = sheet["labels"]
    page = sheet["page"]
    for label in labels:
        name = label["name"]
        if name in linked:
            continue
        # Test the complete name and each visible row at its printed position.
        for row in (label, *label.get("rows", ())):
            x, y, u, v = row["box"]
            center = ((x+u)/2, (y+v)/2)
            own = math.dist(center, anchors[name])
            if any(math.dist(center, xy) <= own for other, xy in anchors.items() if other != name):
                yield f"Page {page}: {name} text center favors another stop or ties"
                break
    for a, b in combinations(labels, 2):
        if _stacked(a, b):
            yield f"Page {page}: {a['name']} / {b['name']} stacked too closely"


def associations(sheet, control):
    """Association diagnostics keyed by printed name. A leader can resolve a negative margin.

    Two distinct labels with close, substantially aligned rows merit inspection.
    A verified word break within one name is not a pair of neighbouring labels.
    """
    anchors = registered_stops(sheet, control["stops"])
    masks = _backgrounds(sheet)
    links = _links(sheet, masks, anchors)
    layers = {k: union_all([g for role, g in control["objects"].values() if role == k]) for k in HALF_WIDTH}
    water = union_all([g for role, g in control["objects"].values() if role == "water"])
    labels = {label["name"]: label for label in sheet["labels"]}

    def margin(shape, name):
        distances = {k: shape.distance(Point(xy)) for k, xy in anchors.items()}
        own = distances.pop(name)
        other = min(distances, key=distances.get, default=None)
        return other, distances[other]-own if other is not None else None

    rows = {}
    for key, (name, _) in control["stops"].items():
        label = labels[name]
        rect = box(*label["box"])
        other, distance = margin(rect, name)
        rival, center = margin(rect.centroid, name)
        line = links.get(name)
        row = dict(stop_id=key, leader_pt=line.length if line is not None else 0.,
                   water_backing_pt2=masks[name].intersection(water).area,
                   water_pt=line.intersection(water).length if line is not None else 0.,
                   lines=label.get("lines", 1), nearest_other=other, margin_pt=distance,
                   center_nearest_other=rival, center_margin_pt=center,
                   stacked_with=sorted(k for k, b in labels.items() if k != name and _stacked(label, b)))
        for kind, layer in layers.items():
            total, visible = _crossings(line, layer) if line is not None else (0, 0)
            row[kind+"_crossings"], row[kind+"_outside_dot"] = total, visible
        rows[name] = row
    return rows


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
            total, outside = _crossings(leader, network)
            count += total
            affected += bool(total)
            visible += outside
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
        height = (16/11 + (label.get("lines", 1)-1)*1.15)*label["size"] - 2
        pad = .05*label["size"] if label.get("lines") == 2 else 2
        matches = [r for r in remaining
                   if abs(x-r[0]-pad) < .05 and abs(r[2]-u-pad) < .05
                   and abs((y+v-r[1]-r[3])/2) < .05
                   and abs(r[3]-r[1]-height) < .05]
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

    linked = _links(sheet, masks, anchors)
    for name, line in linked.items():
        start = line.coords[0]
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
    if any(a.intersects(b) for a, b in combinations(linked.values(), 2)):
        issues.append(f"Page {page}: leaders cross")
    if sheet.get("road_clearance") == "2":
        issues.extend(_association_issues(sheet, anchors, linked))
    m = measure(sheet, control)
    unit = "leader" if m["leaders"] == 1 else "leaders"
    return (f"Page {page} has {m['leaders']} {unit}, {m['leader_total_pt']:.1f} pt total, "
            f"{m['leader_max_pt']:.1f} pt longest, {m['road_crossings']} road and "
            f"{m['stream_crossings']} stream centerline contacts, {m['parallel_pt']:.1f} pt near-parallel."), issues
