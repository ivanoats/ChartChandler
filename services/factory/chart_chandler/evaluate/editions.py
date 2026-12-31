"""Independent PDF measurements for the four optional print treatments."""
from collections import Counter, defaultdict
import math

from .atlas import require


# Actual embedded PostScript names and dimensions in typographic points.
# The outer stop diameter is always 8 pt. The route centreline is always 2.5 pt.
EDITION = {
    "field": ("TrebuchetMS-Bold", "TrebuchetMS-Bold", 4.5, 0),
    "classic": ("Georgia-Italic", "TimesNewRomanPS-BoldMT", 5.5, 1.6),
    "transit": ("Arial-Black", "Arial-BoldMT", 6, 2.4),
    "alpine": ("DINCondensed-Bold", "DINAlternate-Bold", 5, 1.2),
}


def check(page, edition, title, bottom, left, palette, position=None, pipeline=None, symbols=None):
    """Verify the glyphs and graphic operators actually painted in each PDF."""
    from .compositions import placement
    position = position or placement(None, 0, bottom-92)
    from . import pipelines
    title_face, label_face, width, hole = EDITION[edition]
    if pipeline:
        faces = pipelines.check_fonts(page, edition, pipeline)
        if faces:
            title_face, label_face = faces
    spans = [s for s in page.marks.spans if s["text"].strip()]
    titles = [s for s in spans if s["text"] == title and abs(s["origin"][1] - position.title) < .05]
    require(len(titles) == 1 and titles[0]["font"] == title_face, "Wrong edition title type")
    labels = [s for s in spans if position.top < s["origin"][1] < bottom]
    require(labels and all(s["font"] == label_face for s in labels), "Wrong edition stop type")

    def matches(key, color):
        return color and math.dist(color, [n/255 for n in bytes.fromhex(palette[key][1:])]) < .001

    # Each clipped route segment and its legend sample must have the same
    # stack of measured strokes, in paint order and on exactly the same path.
    layers = [("paper", width)]
    if edition == "transit":
        layers.extend([("ink", 5.25), ("paper", 4.2)])
    layers.append(("route", 2.5))
    if edition == "classic":
        layers.append(("paper", .55))
    strokes, discs = defaultdict(list), Counter()
    legend_routes = legend_stops = 0
    trees, stitches = [], []
    drawings = page.get_drawings()
    for index, mark in enumerate(drawings):
        r = mark["rect"]
        kind = mark["items"][0][0]
        legend = abs((r.y0 + r.y1) / 2 - position.trail_y) < .05
        if kind == "l" and mark["stroke_opacity"]:
            if abs(mark["width"] - .65) < .01:
                require(edition == "alpine" and matches("ink", mark["color"])
                        and abs(mark["stroke_opacity"] - .4) < .01, "Unexpected woodland texture")
                trees.append(mark["items"])
                continue
            for key, weight in layers:
                if not matches(key, mark["color"]) or abs(mark["width"] - weight) >= .01:
                    continue
                require(mark["stroke_opacity"] == 1, "Faint edition trail stroke")
                path = tuple(mark["items"])
                strokes[path].append((key, weight))
                pattern, phase = mark["dash"] or ([], 0)
                if weight == .55:
                    require(list(pattern) == [2, 2.5] and (not legend or phase == 0),
                            "Wrong classic stitch")
                    if not legend:
                        point = path[0][1]
                        stitches.append(((point.x-left, point.y-position.top), phase))
                else:
                    require(not pattern, "Unexpected dashes in continuous trail")
                if legend and key == "route":
                    require(abs(r.x0-left-position.trail_x) < .05 and abs(r.width-13) < .05, "Wrong edition trail key")
                    legend_routes += 1
                break
        if not mark.get("fill_opacity") or not (kind == "c" or
                (symbols and pipelines.stop_candidate(mark) and (matches("ink", mark["fill"])
                 or matches("paper", mark["fill"])))):
            continue
        centre = (r.x0+r.x1)/2, (r.y0+r.y1)/2
        if matches("ink", mark["fill"]):
            radius = 4
            discs[centre] += 1
            if legend:
                legend_stops += 1
        elif matches("paper", mark["fill"]):
            matches_disc = [p for p, n in discs.items() if n == 1 and math.dist(centre, p) < .005]
            require(hole and len(matches_disc) == 1, "Unexpected edition stop centre")
            radius = hole
            discs[matches_disc[0]] -= 1
        else:
            raise ValueError("Wrong edition stop ink")
        if symbols:
            paper = [v/255 for v in bytes.fromhex(palette["paper"][1:])]
            pipelines.stop_path(mark, symbols, radius, centre, radius == 4 and not legend, paper,
                                drawings[index-1] if index else None)
        require(mark["fill_opacity"] == 1 and abs(r.width-2*radius) < .05 and abs(r.height-2*radius) < .05,
                "Wrong edition stop diameter")
    require(all(paint == layers for paint in strokes.values()) and legend_routes == 1,
            "Incomplete edition trail or key")
    require(legend_stops == 1 and all(n == int(not hole) for n in discs.values()),
            "Incomplete edition stop or key")

    return dict(stitches=stitches, trees=_trees(trees, bottom, left, position) if edition == "alpine" else [])


def _trees(marks, bottom, left, position=None):
    """Reconstruct both chevrons, rejecting a lone row or a missing key."""
    from .compositions import placement
    position = position or placement(None, 0, bottom-92)
    anchors = [Counter(), Counter()]
    for items in marks:
        require(len(items) == 2, "Malformed woodland texture")
        (_, a, b), (_, start, c) = items
        index = int(c.x-a.x > 3.5)
        require(b == start and abs(a.y-c.y) < .01 and abs((a.x+c.x)/2-b.x) < .01
                and abs(c.x-a.x-(3+index)) < .01 and abs(a.y-b.y-(2+.5*index)) < .01,
                "Malformed woodland chevron")
        anchors[index][round(b.x, 2), round(a.y-2*index, 2)] += 1
    require(anchors[0] == anchors[1],
            "Unpaired woodland chevron")
    require(sum(n for (_, y), n in anchors[0].items() if abs(y-position.wood) < .02) == 1,
            "Missing woodland key texture")

    return [(x-left, y-position.top) for x, y in anchors[0].elements() if position.top <= y <= bottom]


def check_registration(sheet, control):
    """Check projected dash phase and woodland texture independently at sheet joins."""
    edition = control["request"]["answers"]["edition"]
    if edition == "classic":
        from shapely.geometry import Point
        route = control["full_route"]
        for point, phase in sheet["edition"]["stitches"]:
            require(abs(math.remainder(route.project(Point(point)) - phase, 4.5)) < .01,
                    "Classic stitch phase differs from projected chainage")
    if edition != "alpine":
        return

    from shapely import contains_xy
    ox, oy = control["grid"]
    positions = Counter()
    for x, y in sheet["edition"]["trees"]:
        col, row = round((x-ox)/15), round((y-oy)/15)
        require(math.dist((x, y), (ox+15*col, oy+15*row)) < .02, "Woodland texture off projected grid")
        positions[col, row] += 1

    # Check every point on the full frame grid against each source polygon
    # separately. Overlapping woods contribute one glyph each.
    _, _, width, height = control["frame"]
    grid = [(x, y) for x in range(math.ceil(width/15)) for y in range(math.ceil(height/15))]
    xs = [ox+15*x for x, y in grid]
    ys = [oy+15*y for x, y in grid]
    expected = Counter()
    for kind, obj in control["objects"].values():
        if kind == "woodland":
            mask = contains_xy(obj.buffer(-2.6), xs, ys)
            expected.update(g for g, inside in zip(grid, mask, strict=True) if inside)
    require(expected == positions, "Wrong woodland coverage or texture density")
