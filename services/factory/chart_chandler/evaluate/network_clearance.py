"""Measure printed stop labels and leaders against independently projected linework."""
from itertools import combinations, pairwise
import math

from shapely import LineString, Point, Polygon, box, get_parts, union_all

from .atlas import registered_stops, require
from .print_stages import ASSOCIATION_VERSIONS, SHORELINE_VERSIONS


# Include the full painted road casing, not just its 1.5 pt interior.
HALF_WIDTH = {"road": 1.15, "stream": .55}
LEADER_RADIUS = 2.25 / 2


def _widths(sheet):
    """Composition sets the road and stream casings. Edition sets the trail casing."""
    if "press_clearance" not in sheet:
        return HALF_WIDTH
    if sheet["composition"] == "folio":
        return {"road": 2.75 / 2, "stream": .55}
    return {"road": 1.15, "stream": 2.15 / 2}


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


def _wide_offset(size):
    """Only this larger step can open space for a neighboring name."""
    return min(6., .5*size)


def _aligned_step(top, bottom, overhangs, *, centered):
    if abs(bottom[1]-top[3]) >= .001:
        return False
    if abs(bottom[0]-top[0]) < .001:
        return bottom[2] < top[2]-.05
    if abs(bottom[2]-top[2]) < .001:
        return bottom[0] < top[0]-.05
    if top[2]-top[0] >= bottom[2]-bottom[0]-.05:
        return False
    if centered and abs((top[0]+top[2]-bottom[0]-bottom[2])/2) < .001:
        return True
    return top[0] < bottom[2] and any(abs(top[2]-bottom[2]-shift) < .001 for shift in overhangs)


def _step_extent(top, bottom):
    return min(top[0], bottom[0]), top[1], max(top[2], bottom[2]), bottom[3]


def _join_steps(sheet, height, overhangs, *, centered):
    """Require adjoining half-height fills with a versioned shorter top line."""
    halves = [r for r in sheet["backings"] if abs(r[3]-r[1]-height/2) < .05]
    if not halves:
        return
    require(len(set(halves)) == len(halves), "Duplicate stepped background")
    steps = {}
    for top in halves:
        matches = [r for r in halves if _aligned_step(top, r, overhangs, centered=centered)]
        if not matches:
            continue
        require(len(matches) == 1, "Ambiguous stepped background")
        bottom = matches[0]
        extent = _step_extent(top, bottom)
        require(extent not in steps and extent not in sheet["backings"], "Duplicate stepped background extent")
        steps[extent] = (top, bottom)
    used = [r for pair in steps.values() for r in pair]
    require(len(set(used)) == len(used) == len(halves), "Missing or ambiguous stepped background")
    sheet["steps"] = steps
    sheet["backings"] = [r for r in sheet["backings"] if r not in halves] + list(steps)


def _painted_bounds(sheet, rect):
    """Include the 0.45 pt press border or underline in all clearance checks."""
    x, y, u, v = rect
    if sheet.get("press_clearance") == "transit":
        return x-.225, y-.225, u+.225, v+.225
    if "press_clearance" in sheet and sheet["composition"] == "frieze":
        return x, y, u, v+.225
    return rect


def _backing(sheet, rect):
    pair = sheet.get("steps", {}).get(rect)
    if pair:
        return union_all([box(*_painted_bounds(sheet, r)) for r in pair])
    return box(*_painted_bounds(sheet, rect))


def _baseline_offset(size):
    """Placement contract in points from the row centre, independent of face metrics."""
    return 3.8 * size / 11


def group_lines(sheet, version, size, ink):
    """Reconstruct a word break only inside one double-height printed background.

    Preserve distinct neighbouring names, including failed overlapping layouts.
    registered_stops checks the joined words against the names for this sheet.
    """
    step, pad = 1.15 * size, .05 * size
    height = 16 * size / 11 - 2 + step
    if version in SHORELINE_VERSIONS:
        offsets = {"3": (), "4": (.15*size,), "5": (.15*size, _wide_offset(size))}
        _join_steps(sheet, height, offsets[version], centered=version == "5")
    face = "LiberationSans-Bold"
    if "press_clearance" in sheet:
        from .pipelines import _PRESS
        face = _PRESS[sheet["press_clearance"]][2]
    labels = sheet["labels"]
    merged = {}
    used = set()
    for x, y, u, v in sheet["backings"]:
        if abs(v - y - height) >= .05:
            continue
        require(version in ASSOCIATION_VERSIONS, "Unexpected two-line name in earlier placement")
        baseline = (v+y) / 2 + _baseline_offset(size)
        indexes = []
        pair = sheet.get("steps", {}).get((x, y, u, v))
        for j, target in enumerate((baseline-step/2, baseline+step/2)):
            left, _, right, _ = pair[j] if pair else (x, y, u, v)
            candidates = [i for i, row in enumerate(labels)
                          if abs(row["baseline"]-target) < .05
                          and abs((row["box"][0]+row["box"][2]-left-right)/2) < .05]
            require(len(candidates) == 1 and candidates[0] not in used,
                    "Missing or ambiguous centered line in label background")
            i = candidates[0]
            row = labels[i]
            require(row["font"] == face and row["color"] == ink and abs(row["size"]-size) < .05,
                    "Changed two-line stop typography")
            indexes.append(i)
            used.add(i)
        first, last = (labels[i] for i in indexes)
        name = first["name"] + " " + last["name"]
        require(len(name.split()) == 2, "Expected two words in wrapped stop name")
        a, b = first["box"], last["box"]
        require(abs(last["baseline"]-first["baseline"]-step) < .05, "Changed stop line spacing")
        if pair:
            if pair[0][0] > pair[1][0]+.001 and (version == "5" or pair[0][2] > pair[1][2]+.001):
                require(a[2]-a[0] < b[2]-b[0], "Offset requires a shorter first word")
            require(all(abs(bounds[0]-r[0]-pad) < .05 and abs(r[2]-bounds[2]-pad) < .05
                        for r, bounds in zip(pair, (a, b), strict=True)), "Changed stepped background padding")
        else:
            require(abs((a[0]+a[2]-b[0]-b[2])/2) < .05, "Changed stop line alignment")
        require(a[3] < b[1] and abs(min(a[0], b[0])-x-pad) < .05 and abs(u-max(a[2], b[2])-pad) < .05,
                "Overlapping lines or wrong label background width")
        merged[indexes[0]] = dict(name=name, size=first["size"], color=first["color"], lines=2,
                                  rows=(first, last), baseline=(first["baseline"]+last["baseline"])/2,
                                  box=(min(a[0], b[0]), a[1], max(a[2], b[2]), b[3]))
        if pair:
            merged[indexes[0]]["steps"] = pair
    sheet["labels"] = [merged.get(i, row) for i, row in enumerate(labels) if i not in used or i in merged]


def _fitted_rows(sheet, label):
    """Check both printed words against their original pair of painted rectangles."""
    pair, rows = label.get("steps", ()), label.get("rows", ())
    if len(pair) != 2 or len(rows) != 2 or label.get("lines") != 2:
        return False
    extent = _step_extent(*pair)
    if extent not in sheet.get("backings", ()) or sheet.get("steps", {}).get(extent) != pair:
        return False
    # A glyph protruding past the seam invalidates the gap.
    return all(box(*rect).covers(box(*row["box"])) for rect, row in zip(pair, rows, strict=True))


def interleaved(sheet, a, b):
    """Allow overlapping envelopes only in the empty corners of two fitted names."""
    if sheet.get("road_clearance") != "5" or _stacked(a, b):
        return False
    if not (_fitted_rows(sheet, a) and _fitted_rows(sheet, b)):
        return False
    upper, lower = sorted((a, b), key=lambda label: label["steps"][0][1])
    top, bottom = lower["steps"]
    if bottom[0] <= upper["steps"][1][0] or abs(top[2]-bottom[2]-_wide_offset(lower["size"])) >= .001:
        return False
    # The four required clearances include pairs at different heights.
    for first in upper["steps"]:
        x, y, u, v = _painted_bounds(sheet, first)
        for second in lower["steps"]:
            left, north, right, south = _painted_bounds(sheet, second)
            if max(left-u, x-right) < 4-.001 and max(north-v, y-south) < 1-.001:
                return False
    return True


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
    # Locate shared runs at their midpoint, but test the full run for visibility.
    points = [(p.interpolate(p.length/2) if p.length else p).coords[0] for p in parts]
    return points, sum(any(math.dist(xy, leader.coords[0]) > 4 for xy in p.coords) for p in parts)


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


def _shore_radius(sheet):
    """Folio outlines every bank. Only Classic has a rim on Frieze sheets."""
    if "press_clearance" not in sheet:
        return 0.
    if sheet["composition"] == "folio":
        return .8 / 2
    return .55 / 2 if sheet["press_clearance"] == "classic" else 0.


def _water(sheet, control):
    """Union the projected fills and actual PDF polygons, including their shores.

    A clipped source may contain an isolated vertex or line with no fill.
    V3 and later require valid printed rings. Earlier proofs only registered the
    shorelines, so omit malformed rings from their optional area metrics.
    """
    fills = [part for kind, geometry in control["objects"].values() if kind == "water"
             for part in get_parts(geometry) if part.area > 0]
    strict = sheet.get("road_clearance") in SHORELINE_VERSIONS
    for coords in sheet.get("layers", {}).get("water", []):
        if len(coords) < 4 or coords[0] != coords[-1]:
            require(not strict, "Unclosed open water fill")
            continue
        polygon = Polygon(coords)
        if not polygon.is_valid or polygon.area <= 0:
            require(not strict, "Invalid open water fill")
            continue
        fills.append(polygon)
    return union_all(fills)


def _text(label):
    return union_all([box(*row["box"]) for row in label.get("rows", (label,))])


def associations(sheet, control):
    """Association diagnostics keyed by printed name. A leader can resolve a negative margin.

    Two distinct labels with close, substantially aligned rows merit inspection.
    A verified word break within one name is not a pair of neighbouring labels.
    """
    anchors = registered_stops(sheet, control["stops"])
    masks = _backgrounds(sheet)
    links = _links(sheet, masks, anchors)
    layers = {k: union_all([g for role, g in control["objects"].values() if role == k]) for k in HALF_WIDTH}
    water = _water(sheet, control)
    if radius := _shore_radius(sheet):
        # Approximate arcs for area diagnostics only. Contact tests below
        # use exact distances from the unbuffered polygons.
        water = water.buffer(radius, quad_segs=32)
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
        # Retain the historical envelope diagnostics. The visible rows can
        # leave a notch that points towards a different, competing marker.
        text = _text(label)
        text_rival, text_margin = margin(text, name)
        centers = [margin(box(*r["box"]).centroid, name)[1] for r in label.get("rows", (label,))]
        other, distance = margin(rect, name)
        rival, center = margin(rect.centroid, name)
        line = links.get(name)
        row = dict(stop_id=key, contacts=[], leader_pt=line.length if line is not None else 0.,
                   water_text_pt2=text.intersection(water).area,
                   text_nearest_other=text_rival, text_margin_pt=text_margin, row_center_margins_pt=centers,
                   water_backing_pt2=masks[name].intersection(water).area,
                   water_pt=line.intersection(water).length if line is not None else 0.,
                   lines=label.get("lines", 1), nearest_other=other, margin_pt=distance,
                   center_nearest_other=rival, center_margin_pt=center,
                   stacked_with=sorted(k for k, b in labels.items() if k != name and _stacked(label, b)))
        for kind, layer in layers.items():
            points, visible = _crossings(line, layer) if line is not None else ([], 0)
            row["contacts"].extend(dict(kind=kind, point=xy) for xy in points)
            row[kind+"_crossings"], row[kind+"_outside_dot"] = len(points), visible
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
    # Keep the envelope for association checks, but never count linework
    # visible through an unpainted corner as text on a road or stream.
    labels = [_text(label) for label in sheet["labels"]]
    result = dict(page=sheet["page"], labels=len(labels), leaders=len(leaders),
                  leader_total_pt=sum(lengths, 0.), leader_max_pt=max(lengths, default=0.))
    water = _water(sheet, control)
    backings = [_backing(sheet, r) for r in sheet.get("backings", [])]
    shore = _shore_radius(sheet)
    result["water_hits"] = sum(rect.distance(water) <= shore for rect in labels)
    if "backings" in sheet:
        result["water_backings"] = sum(mask.distance(water) <= shore for mask in backings)
    result["water_leaders"] = sum(line.distance(water) <= LEADER_RADIUS + shore for line in leaders)
    close = [[] for _ in leaders]
    for kind, radius in _widths(sheet).items():
        network = union_all([line for role, line in control["objects"].values() if role == kind])
        result[kind+"_hits"] = sum(rect.intersects(network) for rect in labels)
        if "backings" in sheet:
            result[kind+"_backings"] = sum(mask.distance(network) <= radius for mask in backings)
        count = affected = visible = 0
        for leader, strips in zip(leaders, close, strict=True):
            points, outside = _crossings(leader, network)
            count += len(points)
            affected += bool(points)
            visible += outside
            strips.extend(_parallel(leader, network))
        result[kind+"_crossings"] = count
        result[kind+"_leaders"] = affected
        result[kind+"_outside_dot"] = visible
    result["parallel_pt"] = sum((line.intersection(union_all(strips)).length
                                 for line, strips in zip(leaders, close, strict=True) if strips), 0.)
    return result


def covered_streams(sheet, control, issues=None):
    """Names whose text or printed background touches a stream stroke, for any print request.

    The combined clearance option verifies exact backgrounds first. Reuse its
    findings so that one sheet cannot carry two different answers.
    """
    names = sorted(label["name"] for label in sheet["labels"])
    if issues is not None:
        return [name for name in names if f"Page {sheet['page']}: {name} covers a stream" in issues]
    streams = union_all([line for role, line in control["objects"].values() if role == "stream"]
                        + [LineString(coords) for coords in sheet["layers"].get("stream", [])])
    if "press_clearance" in sheet:
        masks = _backgrounds(sheet)
        radius = _widths(sheet)["stream"]
        return sorted(label["name"] for label in sheet["labels"]
                      if min(masks[label["name"]].distance(streams), _text(label).distance(streams)) <= radius)
    found = []
    for label in sheet["labels"]:
        text = box(*label["box"])
        # A background belongs to the name it surrounds. Ignore larger panels.
        marks = [text, *(box(*r) for r in sheet.get("paper_rects", ())
                         if box(*r).contains(text.centroid) and r[2]-r[0] <= text.bounds[2]-text.bounds[0] + 12
                         and r[3]-r[1] <= 2*label["size"])]
        if min(mark.distance(streams) for mark in marks) <= HALF_WIDTH["stream"]:
            found.append(label["name"])
    return sorted(found)


def stream_report(sheets):
    """One sentence for the reviewer from (page, stop names, covered names or None without streams).

    Count the stop names on every sheet. List covered names until the line gets long.
    """
    names = sum(count for _, count, _ in sheets)
    covered = [(page, name) for page, _, found in sheets for name in found or ()]
    if not covered:
        return f"Streams: all {names} stop names clear of every stream."
    shown = [f"{name} (page {page})" for page, name in covered[:12]]
    more = len(covered) - len(shown)
    return (f"Streams: {len(covered)} of {names} stop names cover a stream: " + ", ".join(shown)
            + (f" and {more} more." if more else "."))


def _backgrounds(sheet):
    """Match by painted extents. Rectangle order alone cannot establish association."""
    masks = {}
    remaining = list(sheet["backings"])
    for label in sheet["labels"]:
        x, y, u, v = label["box"]
        height = (16/11 + (label.get("lines", 1)-1)*1.15)*label["size"] - 2
        pad = .05*label["size"] if label.get("lines") == 2 else 2
        center = (y+v)/2
        if "press_clearance" in sheet:
            center = label["baseline"] - _baseline_offset(label["size"])
        matches = [r for r in remaining
                   if abs(x-r[0]-pad) < .05 and abs(r[2]-u-pad) < .05
                   and abs(center-(r[1]+r[3])/2) < .05
                   and abs(r[3]-r[1]-height) < .05]
        require(len(matches) == 1, f"Missing or ambiguous label background for {label['name']}")
        remaining.remove(matches[0])
        masks[label["name"]] = _backing(sheet, matches[0])
    require(not remaining, "Unexpected label background")
    return masks


def _obstructions(sheet, control, masks):
    issues = []
    page = sheet["page"]
    for kind, radius in _widths(sheet).items():
        # Also inspect the actual strokes. A displacement allowed by the
        # registration tolerance must not erase the gap next to a name.
        paths = [line for role, line in control["objects"].values() if role == kind]
        paths.extend(LineString(coords) for coords in sheet["layers"].get(kind, []))
        for label in sheet["labels"]:
            name = label["name"]
            mask = masks[name]
            if "press_clearance" in sheet:
                mask = mask.union(_text(label))
            if any(mask.distance(path) <= radius for path in paths):
                issues.append(f"Page {page}: {name} covers a {kind}")

    return issues


def _leader_issues(sheet, control, anchors, masks, linked):
    page = sheet["page"]
    issues = []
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
    return issues


def inspect(sheet, control, anchors, *, networks=True):
    """Verify links and placements in both modes. Only joint clearance blocks network contact."""
    masks = _backgrounds(sheet)
    page = sheet["page"]
    issues = []
    if sheet.get("road_clearance") == "5" or "press_clearance" in sheet:
        # Painted envelopes extend beyond the words. Even if the text boxes
        # miss each other, only empty corners can share that extra space.
        for a, b in combinations(sheet["labels"], 2):
            first, second = a["name"], b["name"]
            if masks[first].envelope.intersects(masks[second].envelope) and not interleaved(sheet, a, b):
                issues.append(f"Page {page}: {first} / {second} overlap")
    if networks:
        issues.extend(_obstructions(sheet, control, masks))
    linked = _links(sheet, masks, anchors)
    issues.extend(_leader_issues(sheet, control, anchors, masks, linked))
    if sheet.get("road_clearance") in ASSOCIATION_VERSIONS:
        issues.extend(_association_issues(sheet, anchors, linked))
    if sheet.get("road_clearance") in SHORELINE_VERSIONS:
        water = _water(sheet, control)
        shore = _shore_radius(sheet)
        for label in sheet["labels"]:
            name = label["name"]
            if min(masks[name].distance(water), _text(label).distance(water)) <= shore:
                issues.append(f"Page {page}: {name} covers open water")
            # Include the 2.25 pt leader casing, even where obscured by the stop dot.
            if name in linked and linked[name].distance(water) <= LEADER_RADIUS + shore:
                issues.append(f"Page {page}: {name} leader touches open water")
    m = measure(sheet, control)
    unit = "leader" if m["leaders"] == 1 else "leaders"
    return (f"Page {page} has {m['leaders']} {unit}, {m['leader_total_pt']:.1f} pt total, "
            f"{m['leader_max_pt']:.1f} pt longest, {m['road_crossings']} road and "
            f"{m['stream_crossings']} stream centerline contacts, {m['parallel_pt']:.1f} pt near-parallel."), issues
