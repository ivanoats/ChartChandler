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
        nearest = min(plate.stops, key=lambda s: dist(s["point"], point.coords[0]))
        gap = dist(nearest["point"], point.coords[0])
        if gap <= 4:
            names = [nearest["name"]]
        elif close > 8:
            west = [s for s in plate.stops if s["point"][0] < point.x]
            east = [s for s in plate.stops if s["point"][0] >= point.x]
            if not west or not east:
                continue
            names = [min(group, key=lambda s: abs(s["point"][0]-point.x))["name"] for group in (west, east)]
        else:
            continue
        result[str(n)] = dict(center=list(point.coords[0]), names=names, stop_distance_pt=round(gap, 2))
    return result


def resolve(plate, choice):
    if (not isinstance(choice, dict) or set(choice) != {"crossing", "zoom", "front", "framing"}
            or type(choice["zoom"]) is not int or choice["zoom"] not in ZOOMS
            or choice["framing"] not in tuple(FRAMING) or choice["front"] not in FRONT or not isinstance(choice["crossing"], str)):
        raise ValueError("Invalid crossing design")
    selected = targets(plate).get(choice["crossing"])
    if not selected:
        raise ValueError("Unmeasured crossing")
    if selected["stop_distance_pt"] <= 4 and (choice["zoom"] < 8 or choice["framing"] == "north"):
        raise ValueError("Keep the Pine Flats stop in view and clear of the stream")
    return {**choice, **selected}


def locator(paper):
    # Below trail, streams, labels and stops. The circle locates the crossing,
    # it does not claim to show the boundaries of the enlarged window.
    xy = paper.offset(paper.detail["center"])
    for color, width in [(paper.palette["paper"], 2.6), (ACCENT, 1.5)]:
        paper.page.draw_circle(xy, 9, color=color, width=width, fill=None)


def header(paper, title, plate, number, count):
    detail, page = paper.detail, paper.page
    zoom, front = detail["zoom"], detail["front"]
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
    x0, y0, x1, y1 = WINDOW
    x0, x1 = x0+paper.left, x1+paper.left
    window = box(x0, y0, x1, y1)
    cx, cy = detail["center"]

    def enlarge(xy):
        return ((x0+x1)/2 + (xy[0]-cx)*zoom, (y0+y1)/2 + FRAMING[detail["framing"]] + (xy[1]-cy)*zoom)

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
    page.draw_rect(window.bounds, color=ACCENT, width=1)
