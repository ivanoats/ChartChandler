"""North-up crossing details drawn from the same projected paths as the main map."""
from math import dist

import shapely
from shapely.geometry import LineString, Point, box

ZOOMS = (2, 4, 5, 8, 10, 16)
FRAMING = {"center": 0, "north": 15, "south": -15}
FRONT = ("stream", "route")
ACCENT = (.42, .17, .55)
# Header bounds relative to the binding-safe left margin, in print points.
WINDOW = (216, 36.5, 341.5, 86.5)


# The sheet has 342 points of usable width. The caption column keys both
# details by shape, colour and west-to-east order.
PAIRS = ((128, 36.5, 231.5, 86.5), (238, 36.5, 341.5, 86.5))
OCHRE = (.64, .29, .035)
OFFSETS = {"center": (0, 0), "south": (0, -15), "north": (0, 15),
           "southwest": (10, -10), "northeast": (-10, 10)}


def prior_details():
    """Frozen design decisions from the previous Copper Vale trial."""
    return {"1": dict(crossing="1", zoom=2, framing="center", front="stream"),
            "2": dict(crossing="2", zoom=8, framing="south", front="route")}


def approach(point, trail, streams):
    """Longest continuous crowded reach outside the crossing itself, in print points."""
    # Half widths including casings are 2.25 and .975 pt. Round up to 3.25.
    # Follow only the stream through this crossing, within its local neighbourhood.
    neighbourhood = point.buffer(22)
    band = trail.buffer(3.25).difference(point.buffer(6))
    reaches = []
    for part in shapely.get_parts(streams.intersection(neighbourhood)):
        if part.geom_type != "LineString" or part.distance(point) > .001:
            continue
        for reach in shapely.get_parts(part.intersection(band)):
            if reach.geom_type == "LineString" and reach.length:
                reaches.append(reach)
    if not reaches:
        return dict(length_pt=0, crowded=False)
    longest = max(reaches, key=lambda l: l.length)
    return dict(length_pt=round(longest.length, 3), crowded=longest.length >= 6,
                bounds_pt=[round(v-o, 3) for v, o in zip(longest.bounds, (point.x, point.y)*2)])


def frames(reach):
    """Only offer crops containing the crossing and the entire measured approach."""
    if not reach["crowded"]:
        return {}
    x0, y0, x1, y1 = reach["bounds_pt"]
    options = {}
    for key, (dx, dy) in OFFSETS.items():
        zooms = [z for z in (2, 2.5, 4, 5, 8, 10, 16)
                 if -49 < dx+z*x0 and dx+z*x1 < 49 and -23 < dy+z*y0 and dy+z*y1 < 23]
        if zooms:
            options[key] = zooms
    return options


def lines(plate, kind):
    return shapely.union_all([LineString(coords) for k, coords in plate.paths if k == kind])


def targets(plate):
    trail, water = lines(plate, "route"), lines(plate, "stream")
    points = list(shapely.get_parts(trail.intersection(water)))
    if any(p.geom_type != "Point" for p in points):
        raise ValueError("Ambiguous crossing geometry")
    result = {}
    for n, point in enumerate(sorted(points, key=lambda p: p.x), 1):
        if not box(32, 21, plate.frame[0]-32, plate.frame[1]-21).contains(point):
            continue
        close = water.intersection(point.buffer(8)).intersection(trail.buffer(2.5)).length
        reach = approach(point, trail, water)
        nearest = min(plate.stops, key=lambda s: dist(s["point"], point.coords[0]))
        gap = dist(nearest["point"], point.coords[0])
        if gap <= 4:
            names = [nearest["name"]]
        elif close > 8 or reach["crowded"]:
            west = [s for s in plate.stops if s["point"][0] < point.x]
            east = [s for s in plate.stops if s["point"][0] >= point.x]
            if not west or not east:
                continue
            names = [min(group, key=lambda s: abs(s["point"][0]-point.x))["name"] for group in (west, east)]
        else:
            continue
        result[str(n)] = dict(center=list(point.coords[0]), names=names, approach=reach, stop_distance_pt=round(gap, 2))
    return result


def resolve(plate, choice, *, additional=False):
    if (not isinstance(choice, dict) or set(choice) != {"crossing", "zoom", "front", "framing"}
            or type(choice["zoom"]) not in (int, float) or not isinstance(choice["framing"], str)
            or choice["front"] not in FRONT or not isinstance(choice["crossing"], str)):
        raise ValueError("Invalid crossing design")
    if not additional and (type(choice["zoom"]) is not int or choice["zoom"] not in ZOOMS
                           or choice["framing"] not in FRAMING):
        raise ValueError("Invalid crossing design")
    selected = targets(plate).get(choice["crossing"])
    if not selected:
        raise ValueError("Unmeasured crossing")
    if additional and choice["zoom"] not in frames(selected["approach"]).get(choice["framing"], []):
        raise ValueError("The second detail must contain a crowded approach")
    if selected["stop_distance_pt"] <= 4 and (choice["zoom"] < 8 or choice["framing"] == "north"):
        raise ValueError("Keep the Pine Flats stop in view and clear of the stream")
    return {**choice, **selected}


def validate_pair(insets):
    prior = prior_details()
    if insets == prior:
        return
    pair = insets.get("2")
    if (insets.get("1") != prior["1"] or not isinstance(pair, list) or len(pair) != 2
            or pair[0] != prior["2"] or not isinstance(pair[1], dict)
            or pair[1].get("crossing") == pair[0]["crossing"]):
        raise ValueError("Retain the previous details and add one distinct sheet 2 crossing")


def locator(paper):
    # Below trail, streams, labels and stops. The circle locates the crossing,
    # it does not claim to show the boundaries of the enlarged window.
    if isinstance(paper.detail, list):
        first, second = paper.detail
        x, y = paper.offset(second["center"])
        for color, width in [(paper.palette["paper"], 2.6), (OCHRE, 1.5)]:
            paper.page.draw_rect((x-9, y-9, x+9, y+9), color=color, width=width)
    else:
        first = paper.detail
    xy = paper.offset(first["center"])
    for color, width in [(paper.palette["paper"], 2.6), (ACCENT, 1.5)]:
        paper.page.draw_circle(xy, 9, color=color, width=width, fill=None)


def header(paper, title, plate, number, count):
    detail, page = paper.detail, paper.page
    if isinstance(detail, list):
        paired_header(paper, title, plate, number, count)
        return
    zoom = detail["zoom"]
    names = detail["names"]
    paper.text(0, 45, f"ROUTE ATLAS   /   {number:02} of {count:02}", 8, "Strong")
    paper.text(0, 68, title, 19, "Title", fit=108)
    paper.text(0, 83, "CHART CHANDLER", 8, "Strong")
    page.draw_circle((paper.left+120, 42), 3.6, color=ACCENT, width=1.4, fill=None)
    page.text(paper.left+128, 45, f"DETAIL   {zoom}×", paper.fonts["Strong"], 10, ACCENT)
    for i, name in enumerate(names):
        paper.text(116, 58+i*12 if len(names) == 2 else 64,
                   name + (" to" if len(names) == 2 and i == 0 else ""), 11, "Strong", fit=96)
    paper.text(116, 83, f"1:{plate.scale//zoom:,}", 10)
    paper.text(209, 83, "N", 9, "Strong", right=True)
    arrow = paper.left+197
    page.draw_line((arrow, 83), (arrow, 74), color=paper.palette["ink"], width=1)
    page.draw_polyline([(arrow-2.4, 78), (arrow, 74), (arrow+2.4, 78)], color=paper.palette["ink"])
    draw_window(paper, plate, detail, WINDOW, ACCENT)


def paired_header(paper, title, plate, number, count):
    page, left = paper.page, paper.left
    paper.text(0, 50, title, 15, "Title", fit=84)
    paper.text(120, 48, f"{number:02} / {count:02}", 8, "Strong", right=True)
    for i, (detail, window, accent) in enumerate(zip(paper.detail, PAIRS, (ACCENT, OCHRE), strict=True)):
        y = 65 + i*16
        if i == 0:
            page.draw_circle((left+4, y-3.5), 3.6, color=accent, width=1.4, fill=None)
            name = detail["names"][0]
        else:
            page.draw_rect((left+.5, y-7, left+7.5, y), color=accent, width=1.4)
            name = "E of " + detail["names"][0]
        paper.text(13, y, name, 10, "Strong", fit=68)
        paper.text(120, y, f"1:{int(plate.scale/detail['zoom']):,}", 9, right=True)
        draw_window(paper, plate, detail, window, accent)


def draw_window(paper, plate, detail, bounds, accent):
    page = paper.page
    zoom, front = detail["zoom"], detail["front"]
    dx, dy = OFFSETS[detail["framing"]]
    x0, y0, x1, y1 = bounds
    x0, x1 = x0+paper.left, x1+paper.left
    window = box(x0, y0, x1, y1)
    cx, cy = detail["center"]

    def enlarge(xy):
        return ((x0+x1)/2 + dx + (xy[0]-cx)*zoom, (y0+y1)/2 + dy + (xy[1]-cy)*zoom)

    page.draw_rect(window.bounds, color=None, fill=paper.palette["land"])
    # A locator diagram needs only the trail, watercourse and stop anchors.
    # Re-stroke the enlarged paths at print weight so the gaps actually grow.
    for key in (("route", "stream") if front == "stream" else ("stream", "route")):
        weight = 2.1 if key == "route" else 1.45
        for kind, coords in plate.paths:
            if kind != key:
                continue
            cut = window.intersection(LineString([enlarge(p) for p in coords]))
            for part in shapely.get_parts(cut):
                if part.geom_type == "LineString" and not part.is_empty:
                    if key == front:
                        page.draw_polyline(part.coords, color=paper.palette["paper"], width=weight+1, line_join=1)
                    page.draw_polyline(part.coords, color=paper.palette[key], width=weight, line_join=1)
    for stop in plate.stops:
        xy = enlarge(stop["point"])
        radius, width = (1.25, .75) if zoom <= 10 else (2.6, 1.1)
        if window.buffer(-radius-width).contains(Point(xy)):
            page.draw_circle(xy, radius, color=paper.palette["ink"], fill=None, width=width)
    page.draw_rect(window.bounds, color=accent, width=1)
