"""Shared route atlas plate in typographic points, drawn as vector PDF or offline SVG."""
from base64 import b64encode
from dataclasses import dataclass
from html import escape
from math import ceil, hypot, isclose
import json
from pathlib import Path

import shapely
from shapely.geometry import LineString, Polygon, box

from ..contracts import ROOT, require_web_workspace
from ..data.catalog import FRAMES
from .print.editions import EDITIONS, FONT_DIR as FONT_DIR, font_names, local_font
from .typefaces import FONT_SET, font_bytes, typeface
from .print.vector import Font, Sheets, pdf_versions

PORTRAIT = tuple(FRAMES["series"]["frame_pt"])
LANDSCAPE = tuple(FRAMES["overview"]["frame_pt"])
LABEL_SIZE = 11
TEMPLATE = ROOT / "apps/map-export/atlas.html"
ORDER = ("woodland", "contour", "water", "stream", "road", "route")
STROKES = {"contour": .4, "stream": 1.1, "road": 1.5, "route": 2.5}
BARS = (100, 200, 500, 1000, 2000, 5000)


OVERVIEW_STYLE = """#prev,#next{display:none}
#sheet::before{content:"Overview  ·  "}
@media(min-width:741px){
  main{max-width:1490px;grid-template-columns:minmax(250px,22%) minmax(0,1fr);column-gap:3vw}
  h1{font-size:clamp(2rem,3.7vw,3.5rem)}
  .kicker{font-size:.65rem;letter-spacing:.1em}
  figure{width:100%}
  ol{display:grid;grid-template-columns:1fr 1fr}
  li button{font-size:.85rem;gap:8px;padding-inline:4px}
}
"""


def _parts(geom, kind):
    if geom.is_empty:
        return
    if geom.geom_type == kind:
        yield geom
    elif hasattr(geom, "geoms"):
        for item in geom.geoms:
            yield from _parts(item, kind)


def _hatch(canvas, woodland, phase=0):
    """Thin diagonals clipped in frame space, anchored to a common projected grid."""
    left, top, right, bottom = woodland.bounds
    start = ceil((left + top - phase) / 8)
    stop = ceil((right + bottom - phase) / 8)
    for i in range(start, stop):
        intercept = i * 8 + phase
        line = LineString([(left, intercept-left), (right, intercept-right)])
        for segment in _parts(woodland.intersection(line), "LineString"):
            canvas.line(segment.coords, "woodland-hatch", .35)


@dataclass(frozen=True)
class Label:
    x: float
    y: float
    width: float
    leader: tuple = ()
    size: int = LABEL_SIZE
    rows: tuple[tuple[str, float], ...] = ()
    stepped: bool = False
    centered_step: bool = False

    def __post_init__(self):
        if self.stepped and (len(self.rows) != 2 or abs(self.rows[0][1] - self.rows[1][1]) <= .1):
            raise ValueError("Stepped names require two rows of distinct widths")
        if self.centered_step and (not self.stepped or self.rows[0][1] >= self.rows[1][1] or self.staggered):
            raise ValueError("Centered steps require a shorter first word and no overhang")

    @property
    def spread(self):
        return self.size * 1.15 / 2 if self.rows else 0

    @property
    def baseline(self):
        return self.y + 3.8 * (self.size / LABEL_SIZE)

    @property
    def pad(self):
        return self.size * .05 if self.rows else 2

    @property
    def half_height(self):
        return 8 * (self.size / LABEL_SIZE) + self.spread

    @property
    def bounds(self):
        half = self.half_height
        return self.x - self.pad, self.y - half, self.x + self.width + self.pad, self.y + half

    @property
    def staggered(self):
        return self.stepped and self.width > max(width for _, width in self.rows)

    @property
    def wide_step(self):
        return self.staggered and isclose(self.width, self.rows[1][1] + min(6., self.size / 2))

    def row_x(self, width):
        """Center a pair, or align each row to its own backing."""
        if self.stepped and not self.centered_step:
            if self.staggered and width == self.rows[1][1]:
                return self.x
            return self.x if self.rows[0][1] == self.width else self.x + self.width - width
        return self.x + (self.width - width) / 2

    @property
    def backings(self):
        a, b, c, d = self.bounds
        if self.stepped:
            w0, w1 = (width for _, width in self.rows)
            return ((self.row_x(w0)-self.pad, b+1, self.row_x(w0)+w0+self.pad, self.y),
                    (a, self.y, self.x+w1+self.pad, d-1))
        return ((a, b+1, c, d-1),)

    def attached(self, stop, stops):
        """A direct name must be nearer its own marker across the supported faces."""
        if self.leader:
            return True

        def distance(point, top, bottom):
            x, y = point
            return hypot(max(0, self.x - x, x - self.x - self.width), max(0, top - y, y - bottom))

        # Compare text edges, not the backing or centre. Allow for different
        # ascenders and descenders in the PDF and SVG metrics and rounding.
        for ascent in (.78, .96):
            for descent in (.19, .25):
                top = self.baseline - ascent * self.size - self.spread
                bottom = self.baseline + descent * self.size + self.spread
                limit = distance(stop["point"], top, bottom) + .6
                if any(distance(s["point"], top, bottom) < limit for s in stops if s is not stop):
                    return False
        return True

    def conflicts(self, other):
        a, b, c, d = self.bounds
        e, f, g, h = other.bounds
        if a-4 < g and c+4 > e and b-1 < h and d+1 > f:
            # A wide step can leave a free corner above the lower word.
            # Check every painted row, keeping the usual horizontal and
            # vertical gaps. Ordinary labels still reserve the entire box.
            if not (self.stepped and other.stepped):
                return True
            upper, lower = (self, other) if b < f else (other, self)
            if not lower.wide_step or lower.x <= upper.x:
                return True
            for left, top, right, bottom in upper.backings:
                for x, y, u, v in lower.backings:
                    if left-4 < u and right+4 > x and top-1 < v and bottom+1 > y:
                        return True
        for line, rect in ((self.leader, other.bounds), (other.leader, self.bounds)):
            if line and LineString(line).intersects(box(*rect)):
                return True
        return bool(self.leader and other.leader and
                    LineString(self.leader).intersects(LineString(other.leader)))


def _candidates(stop, width, stops, route, placement, frame, size, *, extended=False):
    """Try local point-label positions before more distant positions with leaders."""
    w, h = frame
    x, y = stop["point"]
    # Direct labels sit beside, above/below, or diagonally offset from the marker.
    direct = [(10, 0), (-10-width, 0), (7, -11), (7, 11), (-7-width, -11),
              (-7-width, 11), (-width/2, -16), (-width/2, 16),
              (-width/2, -19), (-width/2, 19), (-width*.8, -18), (-width*.8, 18),
              (-width*.2, -18), (-width*.2, 18)]
    ratio = size / LABEL_SIZE
    options = [Label(x+dx, y+dy*ratio, width, size=size) for dx, dy in direct]
    if extended:
        # A wide name straddling close markers may need a flush edge, or
        # a small slide at the frame boundary, to point to just one of them.
        for offset in (18, 22, 26, 30):
            for dx in (-width, 0, -.5*width, -.8*width, -.2*width):
                left = max(5, min(w-width-5, x+dx))
                for sign in (-1, 1):
                    options.append(Label(left, y + sign*offset*ratio, width, size=size))
    if placement == "leaders":
        for step in (28, 47, 68):
            for direction in (-1, 1):
                for delta in (0, step, -step):
                    tx = max(5, min(w-width-5, x+delta-width/2))
                    ty = y+step*direction
                    end = (max(tx, min(x, tx+width)), ty-8*ratio*direction)
                    options.append(Label(tx, ty, width, ((x, y), end), size))
                    tx = x+step if direction == 1 else x-step-width
                    options.append(Label(tx, y+delta, width, ((x, y), (x+step*direction, y+delta)), size))

    for label in options:
        a, b, c, d = label.bounds
        if a < 2 or b < 2 or c > w-2 or d > h-2:
            continue
        if any(a-6 < px < c+6 and b-6 < py < d+6 for px, py in (s["point"] for s in stops)):
            continue
        if route.intersects(box(a-1, b-1, c+1, d+1)):
            continue
        if label.leader:
            line = LineString(label.leader)
            if line.crosses(route) or any(line.distance(shapely.Point(s["point"])) < 6
                                          for s in stops if s is not stop):
                continue
        yield label


def _layout(stops, route, roads, font, placement, frame, streams=None, water=None, size=LABEL_SIZE):
    """Bound the search. Keep unresolved names visible to independent QA on exhaustion."""
    w, h = frame

    def masks_road(label):
        return roads.distance(box(*label.bounds)) < 2

    def penalty(label):
        if streams is None:
            return masks_road(label)
        # Keep the crossing visible. Short leaders can move a label off a stream,
        # but a long leader can introduce a false connection to another stop.
        mask = box(*label.bounds)
        crossing = streams.intersection(mask).length
        water_area = water.intersection(mask).area
        length = LineString(label.leader).length if label.leader else 0
        return masks_road(label), crossing + water_area / 16 + .32 * length + max(0, length - 42)

    preferred = {}
    for s in stops:
        width = font.text_length(s["name"], fontsize=size)
        x, y = s["point"]
        dx = 7 if x+width+12 <= w else -width-7
        initial = Label(x+dx, y-size, width, size=size)
        # Place names independently on the first pass. Prefer upper right, then
        # lower right if the trail runs under the name. Measure the real type.
        if route.intersects(box(*initial.bounds)):
            lower = Label(x+dx, y+size, width, size=size)
            if not route.intersects(box(*lower.bounds)):
                initial = lower
        # Both right/left offsets can cover the trail at a bend. Check the
        # whole backing, including on a sheet with no name/name collisions.
        if route.distance(box(*initial.bounds)) < 1 or masks_road(initial):
            direct = _candidates(s, width, stops, route, "alternates", frame, size)
            initial = min(direct, key=masks_road, default=initial)
        preferred[s["id"]] = initial

    def clear():
        occupied = []
        for stop in stops:
            label = preferred[stop["id"]]
            if not label.attached(stop, stops):
                return False
            a, b, c, d = label.bounds
            if a < 2 or b < 2 or c > w-2 or d > h-2:
                return False
            if any(a-4 < px < c+4 and b-4 < py < d+4 for px, py in (s["point"] for s in stops)):
                return False
            if any(label.conflicts(other) for other in occupied):
                return False
            occupied.append(label)
        return True

    if placement == "preferred" or (streams is None and clear()):
        return preferred
    choices = {}
    for s in stops:
        initial = preferred[s["id"]]
        choices[s["id"]] = sorted(_candidates(s, initial.width, stops, route, placement, frame, size), key=penalty) or [initial]
    ordered = sorted(choices, key=lambda k: len(choices[k]))
    budget = 5000
    chosen = {}

    def search(i):
        nonlocal budget
        if i == len(ordered):
            return True
        key = ordered[i]
        for label in choices[key]:
            if budget <= 0:
                break
            budget -= 1
            if any(label.conflicts(other) for other in chosen.values()):
                continue
            chosen[key] = label
            if search(i+1):
                return True
            del chosen[key]
        return False

    if not search(0):
        return preferred
    if all(chosen[s["id"]].attached(s, stops) for s in stops):
        return chosen

    # Preserve existing clear layouts. For a geometrically clear but ambiguous
    # solution, retry with a wider range of direct offsets and reject all
    # positions in which a name could be attributed to the wrong stop.
    for stop in stops:
        key = stop["id"]
        initial = preferred[key]
        candidates = _candidates(stop, initial.width, stops, route, placement, frame, size, extended=True)
        choices[key] = sorted((label for label in candidates if label.attached(stop, stops)), key=penalty)
        if not choices[key] and initial.attached(stop, stops):
            choices[key] = [initial]
    chosen.clear()
    ordered = sorted(choices, key=lambda k: len(choices[k]))
    # Both passes share the same per-sheet search budget.
    return chosen if search(0) else preferred


class Plate:
    """Everything drawn in a map frame, including clipped multipart intersections."""
    def __init__(self, features, page, font, placement, *, size=LABEL_SIZE, hatch=False,
                 preparation="atlas", lettering="classic", stream_clearance=False, road_clearance=False,
                 press_clearance=False, shore_width=0.):
        if preparation == "survey":
            from ..design.survey import prepare
            vars(self).update(prepare(features, page, hatch))
        elif preparation == "atlas":
            self._prepare(features, page, hatch)
        else:
            raise ValueError("Unknown geographic preparation")
        if placement in ("stream_labels", "stream_rings", "crossing_clearance"):
            from .print.stream_labels import layout
        elif lettering == "compositor":
            from .print.compositor import layout
        elif lettering == "classic":
            layout = _layout
        else:
            raise ValueError("Unknown label placement")
        route = shapely.MultiLineString([p for k, p in self.paths if k == "route"])
        roads = shapely.MultiLineString([p for k, p in self.paths if k == "road"])
        streams = water = None
        if "frame_pt" in page:
            streams = shapely.MultiLineString([p for k, p in self.paths if k == "stream"])
            water = shapely.union_all([Polygon(p) for k, p in self.paths if k == "water"])
        self.clearance = None
        if road_clearance and not stream_clearance:
            raise ValueError("Road clearance requires stream clearance")
        if stream_clearance:
            if streams is None or layout is not _layout:
                raise ValueError("Stream clearance requires planned classic lettering")
            if road_clearance:
                from .print.network import NetworkClearance
                self.clearance = NetworkClearance(self.stops, self.frame, route, roads, streams, water,
                                                  font=font, press=press_clearance, shore_width=shore_width)
            else:
                from .print.clearance import Clearance
                self.clearance = Clearance(self.stops, self.frame, route, roads, streams, water, press=press_clearance)
            preferred = layout(self.stops, route, roads, font, "preferred", self.frame, streams, water, size)
            self.labels = self.clearance.layout(preferred, placement)
        else:
            self.labels = layout(self.stops, route, roads, font, placement, self.frame, streams, water, size)

    def reposition(self, feature, action):
        """Move one label, leaving every other name and all geography in place.

        If no compatible candidate exists, preserve the drawing. An identical
        sheet cannot resolve a finding in the worker's comparison.
        """
        stop = next((s for s in self.stops if s["id"] == feature), None)
        if not stop or action not in ("alternates", "leaders"):
            raise ValueError("Unsupported label target or placement")
        if self.clearance is not None:
            self.clearance.reposition(stop, self.labels, action)
            return
        old = self.labels[feature]
        route = shapely.MultiLineString([p for k, p in self.paths if k == "route"])
        roads = shapely.MultiLineString([p for k, p in self.paths if k == "road"])
        streams = shapely.MultiLineString([p for k, p in self.paths if k == "stream"])
        from .print import compositor
        if isinstance(old, compositor.Caption):
            water = shapely.union_all([Polygon(p) for k, p in self.paths if k == "water"])
            self.labels[feature] = compositor.reposition(
                feature, action, self.labels, self.stops, self.frame, route, roads, streams, water)
            return
        candidates = _candidates(stop, old.width, self.stops, route, action, self.frame, old.size, extended=True)

        def penalty(label):
            mask = box(*label.bounds)
            return (roads.distance(mask) < 2, streams.intersection(mask).length,
                    LineString(label.leader).length if label.leader else 0)

        options = (label for label in candidates
                   if bool(label.leader) == (action == "leaders") and label.attached(stop, self.stops)
                   and hypot(label.x - old.x, label.y - old.y) >= 4
                   and all(not label.conflicts(other) for k, other in self.labels.items() if k != feature))
        self.labels[feature] = min(options, key=penalty, default=old)

    def _prepare(self, features, page, hatch):
        self.frame = tuple(page.get("frame_pt", PORTRAIT))
        self.scale = page["scale"]
        self.metres = .0254 * self.scale / 72
        x0, y0, x1, y1 = page["extent"]
        self.hatch = hatch
        self.phase = ((y1 - x0) / self.metres) % 8
        frame = box(x0, y0, x1, y1)
        if (abs((x1-x0)/self.metres - self.frame[0]) > .01
                or abs((y1-y0)/self.metres - self.frame[1]) > .01):
            raise ValueError("Atlas extent does not fit the chosen frame at this scale")

        def project(xy):
            return ((xy[0]-x0)/self.metres, (y1-xy[1])/self.metres)

        self.paths = []
        self.tree_origin = ((-x0 / self.metres) % 15, (y1 / self.metres) % 15)
        self.trail_phase = {}
        self.contour_phase = {}
        trail = LineString(next(f["coordinates"] for f in features if f["kind"] == "route"))
        markers = {f["id"]: dict(id=f["id"], name=f["name"], point=project(f["coordinates"]),
                                 km=round(trail.project(shapely.Point(f["coordinates"]))/1000, 2))
                   for f in features if f["kind"] == "stop"}
        self.stops = [markers[key] for key in page["stops"]]
        for kind in ORDER:
            for f in features:
                if f["kind"] != kind:
                    continue
                polygon = kind in ("water", "woodland")
                shape = (Polygon if polygon else LineString)(f["coordinates"])
                for section in _parts(frame.intersection(shape), shape.geom_type):
                    points = list(map(project, (section.exterior if polygon else section).coords))
                    self.paths.append((kind, points))
                    if kind == "route":
                        chainage = trail.project(shapely.Point(section.coords[0]))
                        self.trail_phase[points[0]] = (chainage / self.metres) % 4.5
                    elif kind == "contour":
                        chainage = shape.project(shapely.Point(section.coords[0]))
                        self.contour_phase[points[0]] = (chainage / self.metres) % 4.5

    def draw(self, canvas):
        w, h = self.frame
        canvas.area([(0, 0), (w, 0), (w, h), (0, h)], "land")
        foreground = getattr(canvas, "open_stops", False)
        mark = getattr(canvas, "detail", None)
        for kind, coords in self.paths:
            if mark and kind == "route":
                from .print.crossings import locator
                locator(canvas)
                mark = None
            if foreground and kind == "stream":
                continue
            if kind in STROKES:
                if kind == "road":
                    canvas.line(coords, "ink", canvas.road_casing)
                if kind == "route":
                    canvas.trail(coords, self.trail_phase[coords[0]])
                elif kind == "contour":
                    canvas.contour(coords, self.contour_phase[coords[0]])
                else:
                    canvas.line(coords, kind, STROKES[kind])
            else:
                canvas.area(coords, kind)
                if self.hatch and kind == "woodland":
                    _hatch(canvas, Polygon(coords), self.phase)
        for label in self.labels.values():
            if label.leader:
                canvas.line(label.leader, "paper", 2.25)
                canvas.line(label.leader, "ink", .75)
        for stop in self.stops:
            canvas.stop(stop, self.labels[stop["id"]])
        if foreground:
            # Draw each original path exactly once. The stream remains visible
            # through the open center, including where trail and stream meet.
            for kind, coords in self.paths:
                if kind == "stream":
                    if canvas.stream_edge:
                        canvas.line(coords, "paper", STROKES[kind] + .85)
                    canvas.line(coords, kind, STROKES[kind])


class Svg:
    road_casing = STROKES["road"] + .8

    def __init__(self, palette):
        self.palette = palette
        self.parts = []

    def trail(self, coords, phase=0):
        self.line(coords, "paper", STROKES["route"] + 2)
        self.line(coords, "route", STROKES["route"])

    def contour(self, coords, phase):
        self.line(coords, "contour", STROKES["contour"])

    def _path(self, tag, coords, key, attrs):
        points = " ".join(f"{x:.3f},{y:.3f}" for x, y in coords)
        self.parts.append(f'<{tag} class="{key}" points="{points}" {attrs}/>')

    def line(self, coords, key, width):
        self._path("polyline", coords, key, f'stroke="{self.palette[key]}" stroke-width="{width}" fill="none"')

    def area(self, coords, key):
        self._path("polygon", coords, key, f'fill="{self.palette[key]}"')

    def stop(self, stop, label):
        x, y = stop["point"]
        sid = escape(stop["id"], quote=True)
        self.parts.append(f'<circle class="stop-symbol" data-id="{sid}" cx="{x:.3f}" cy="{y:.3f}" '
                          'r="4" fill="var(--ink)" stroke="var(--paper)" stroke-width="1.4"/>')
        self.parts.append(f'<text class="stop-label" data-id="{sid}" x="{label.x:.3f}" '
                          f'y="{label.baseline:.3f}" font-size="{label.size}">{escape(stop["name"])}</text>')


class Paper:
    top = 92
    symbols = "round"
    open_stops = False
    stream_edge = False
    detail = None
    road_casing = STROKES["road"] + .8

    def __init__(self, page, fonts, palette, left, edition=None):
        self.edition = edition
        self.style = EDITIONS.get(edition)
        self.page = page
        self.fonts = fonts
        self.palette = {k: tuple(c/255 for c in bytes.fromhex(v[1:])) for k, v in palette.items()}
        self.left = left

    def offset(self, point):
        return (self.left+point[0], self.top+point[1])

    def line(self, coords, key, width):
        self.page.draw_polyline([self.offset(p) for p in coords], color=self.palette[key],
                                width=width, line_join=1, close_path=False)

    def area(self, coords, key):
        self.page.draw_polyline([self.offset(p) for p in coords], fill=self.palette[key],
                                color=None, close_path=True)
        if self.edition == "classic" and key == "water":
            self.line(coords, "stream", .55)
        if self.edition == "alpine" and key == "woodland":
            # Only complete boughs inside the clipped woodland. The projected
            # origin keeps their spacing and positions fixed at sheet joins.
            woods = Polygon(coords).buffer(-2.6)
            if woods.is_empty:
                return
            x0, y0, x1, y1 = woods.bounds
            ox, oy = self.tree_origin
            shapely.prepare(woods)
            for row in range(ceil((y0-oy)/15), ceil((y1-oy)/15)):
                for col in range(ceil((x0-ox)/15), ceil((x1-ox)/15)):
                    x, y = ox+col*15, oy+row*15
                    if shapely.contains_xy(woods, x, y):
                        self.bough(x, y)

    def bough(self, x, y):
        self.page.canvas.saveState()
        self.page.canvas.setStrokeAlpha(.4)
        self.line([(x-1.5, y), (x, y-2), (x+1.5, y)], "ink", .65)
        self.line([(x-2, y+2), (x, y-.5), (x+2, y+2)], "ink", .65)
        self.page.canvas.restoreState()

    def trail(self, coords, phase=0):
        # The legend and every clipped trail segment share the same stack.
        self.line(coords, "paper", self.style.casing if self.style else STROKES["route"]+2)
        if self.edition == "transit":
            self.line(coords, "ink", 5.25)
            self.line(coords, "paper", 4.2)
        self.line(coords, "route", STROKES["route"])
        if self.edition == "classic":
            self.page.canvas.saveState()
            self.page.canvas.setDash([2, 2.5], phase)
            self.line(coords, "paper", .55)
            self.page.canvas.restoreState()

    def text(self, x, y, text, size=9, font="Sans", right=False, fit=None, color="ink"):
        width = self.fonts[font].text_length(text, fontsize=size)
        if fit and width > fit:
            size *= fit/width
            width = fit
        self.page.text(self.left+x-(width if right else 0), y, text, self.fonts[font], size, self.palette[color])

    def contour(self, coords, phase=0):
        if self.symbols == "diamond":
            # The first visible point inherits its distance along the full
            # source contour so the dashes match across overlapping sheets.
            self.page.canvas.saveState()
            self.page.canvas.setDash([3, 1.5], phase)
            self.line(coords, "contour", STROKES["contour"])
            self.page.canvas.restoreState()
        else:
            self.line(coords, "contour", STROKES["contour"])

    def marker(self, xy, *, key=False):
        if self.open_stops:
            # One annular filled path with a transparent aperture. A white
            # center would erase the very crossing the reader needs to see.
            x, y = xy[0], self.page.height - xy[1]
            canvas = self.page.canvas
            ring = canvas.beginPath()
            ring.arc(x-4, y-4, x+4, y+4, 0, 360)
            ring.arcTo(x-2.65, y-2.65, x+2.65, y+2.65, 0, -360)
            ring.close()
            canvas.setFillColorRGB(*self.palette["ink"])
            canvas.drawPath(ring, stroke=0, fill=1)
            return

        def paint(r, fill, stroke=None):
            if self.symbols == "round":
                self.page.draw_circle(xy, r, color=stroke, width=1.4 if stroke else 1, fill=fill)
            elif self.symbols == "diamond":
                x, y = xy
                points = [(x, y-r), (x+r, y), (x, y+r), (x-r, y), (x, y-r)]
                # Paint the halo first so it cannot narrow the Transit ring.
                if stroke:
                    self.page.draw_polyline(points, color=stroke, width=1.4, line_join=1, close_path=True)
                self.page.draw_polyline(points, color=None, fill=fill, close_path=True)
            else:
                raise ValueError("Unsupported stop symbol")

        paint(4, self.palette["ink"], None if key else self.palette["paper"])
        if self.style and self.style.aperture:
            paint(self.style.aperture, self.palette["paper"])

    def stop(self, stop, label):
        self.marker(self.offset(stop["point"]))
        # A translucent backing preserves contrast across all palette treatments.
        if isinstance(label, Label):
            backings = label.backings
        else:
            a, b, c, d = label.bounds
            backings = ((a, b+1, c, d-1),)
        for x, y, u, v in backings:
            self.page.draw_rect((*self.offset((x, y)), *self.offset((u, v))),
                                color=self.palette["ink"] if self.edition == "transit" else None,
                                width=.45, fill=self.palette["paper"],
                                fill_opacity=1 if self.edition == "transit" else .86)
        if isinstance(label, Label) and label.rows:
            for (text, width), shift in zip(label.rows, (-label.spread, label.spread), strict=True):
                x = label.row_x(width)
                self.text(x, self.top+label.baseline+shift, text,
                          size=label.size, font="Strong")
        else:
            self.text(label.x, self.top+label.baseline, stop["name"], size=label.size, font="Strong")

    def sheet(self, title, plate, number, count, *, neutral=False):
        p, ink, paper = self.page, self.palette["ink"], self.palette["paper"]
        w, h = plate.frame
        p.draw_rect(p.rect, color=None, fill=paper)
        left, right = self.left, self.left+w
        if self.detail:
            from .print.crossings import header
            header(self, title, plate, number, count)
        else:
            imprint = "" if neutral else "CHART CHANDLER    /    "
            overview = plate.frame == LANDSCAPE
            self.text(0, 44, imprint + ("ROUTE OVERVIEW" if overview else "ROUTE ATLAS"), 8, "Strong")
            self.text(w, 44, "TRAIL ENDPOINTS" if overview else f"SHEET   {number:02}   /   {count:02}", 8, "Strong", True)
            route = self.palette["route"]
            if self.edition == "field":
                p.draw_line((left, 49), (right, 49), color=route, width=1.5)
            elif self.edition == "classic":
                p.draw_line((left, 49), (right, 49), color=ink, width=.45)
                p.draw_line((left, 51), (right, 51), color=ink, width=.25)
            elif self.edition == "transit":
                p.draw_rect((left, 50, right, 92), color=None, fill=ink)
            elif self.edition == "alpine":
                p.draw_rect((left, 56, left+4, 78), color=None, fill=route)
            head = "paper" if self.edition == "transit" else "ink"
            inset = {"transit": 6, "alpine": 10}.get(self.edition, 0)
            end = 6 if self.edition == "transit" else 0
            self.text(inset, 77, title, 25, "Title", fit=(w/2-12 if overview else w-70)-inset-end, color=head)
            if overview:
                start, finish = min(plate.stops, key=lambda s:s["km"]), max(plate.stops, key=lambda s:s["km"])
                self.text(w-end, 77, f"{start['name']} to {finish['name']}", 11, "Strong", True, fit=w/2, color=head)
            else:
                # Overlapping intervals show the actual shared fraction of adjoining sheets.
                interval = 58 / (1 + .8*(count-1))
                for index in range(count):
                    x = right-58-end+index*.8*interval
                    p.draw_rect((x, 65, x+interval, 76), color=self.palette[head], width=.55,
                                fill=self.palette[head] if number == index+1 else None)
        self.tree_origin = plate.tree_origin
        plate.draw(self)
        p.draw_rect((left, 92, right, 92+h), color=ink, width=self.style.border if self.style else .5)
        if self.edition == "classic":
            p.draw_rect((left-2, 90, right+2, 94+h), color=ink, width=1)
        elif self.edition == "alpine":
            # Reinforce the corners without introducing unlabelled grid values.
            for x, dx in ((0, 13), (w, -13)):
                for y, dy in ((0, 13), (h, -13)):
                    self.line([(x, y+dy), (x, y), (x+dx, y)], "ink", 2)

        units = max(n for n in BARS if n/plate.metres <= 95)
        length = units/plate.metres
        self.line([(0, h+21), (length, h+21)], "ink", 2)
        for x in (0, length):
            self.line([(x, h+17), (x, h+22)], "ink", .85)
        if self.edition == "classic":
            for index in range(4):
                p.draw_rect((left+index*length/4, h+109, left+(index+1)*length/4, h+113),
                            color=ink, width=.5, fill=ink if index%2 == 0 else paper)
        elif self.edition in ("field", "alpine"):
            divisions = 5 if self.edition == "field" else 2
            for i in range(1, divisions):
                x = i*length/divisions
                self.line([(x, h+18), (x, h+21)], "ink", .7)
        elif self.edition == "transit":
            p.draw_rect((left, h+123, right, h+146), color=None, fill=self.palette["land"])
        self.text(length+6, h+116, f"{units} m", 9, "Strong")
        self.text(166 if plate.frame == PORTRAIT else w/2-20, h+116, f"1:{plate.scale:,}", 10, "Strong")
        self.text(w, h+116, "Grid north up", 9, right=True)

        items = [("route", "Trail"), ("ink", "Stop"), ("road", "Road"),
                 ("stream", "Stream"), ("water", "Water"), ("contour", "Contour"),
                 ("woodland", "Woodland")]
        widths = [16 + self.fonts["Sans"].text_length(name, fontsize=9) for _, name in items]
        gap = (w-sum(widths))/(len(items)-1)
        x = 0
        for (key, name), advance in zip(items, widths):
            if key == "ink":
                self.marker((left+x+6, h+135), key=True)
            elif key == "route" and self.style:
                self.trail([(x, h+43), (x+13, h+43)])
            elif key in ("water", "woodland"):
                rim = self.palette["stream"] if key == "water" and self.edition == "classic" else None
                p.draw_rect((left+x, h+130, left+x+13, h+139), color=rim, width=.55, fill=self.palette[key])
                if self.edition == "alpine" and key == "woodland":
                    self.bough(x+6.5, h+42.5)
                if plate.hatch and key == "woodland":
                    _hatch(self, box(x, h+38, x+13, h+47))
            else:
                if key == "road":
                    self.line([(x, h+43), (x+13, h+43)], "ink", self.road_casing)
                if key == "stream" and self.stream_edge:
                    self.line([(x, h+43), (x+13, h+43)], "paper", STROKES[key] + .85)
                self.line([(x, h+43), (x+13, h+43)], key, STROKES[key])
            self.text(x+16, h+138, name, 9)
            x += advance + gap
        if self.edition != "transit":
            self.line([(0, h+55), (w, h+55)], "ink", .4)
        if self.edition == "alpine":
            self.line([(0, h+32), (w, h+32)], "ink", .5)
        self.text(0, h+159, "Synthetic test data", 8, "Strong")
        self.text(w, h+159, "Fictional geography  /  Not for navigation", 8, right=True)


def _clearance_options(spec, answers):
    clearance = answers.get("stream_clearance") is True
    roads = answers.get("road_clearance") is True
    if not clearance:
        if roads:
            raise ValueError("Road clearance requires stream clearance")
        return False, False
    if (spec["medium"] != "print" or "water" not in answers.get("needs", [])
            or {"stream_review", "crossing_insets", "paired_insets"} & answers.keys()):
        raise ValueError("Stream clearance requires a standard water-aware print request")
    stages = dict(imprint="neutral", pipeline="press", preparation="atlas", lettering="classic", rasterizer="pdfium")
    if stages.keys() & answers.keys() and (
            any(answers.get(key) != value for key, value in stages.items()) or not spec["synthetic"]
            or answers.get("geography", {}).get("source") not in {"juniper-wash", "copper-vale"}):
        raise ValueError("Print editions with clearance require a supported atlas press treatment")
    return True, roads


def _clearance_versions(plates, roads):
    versions = {"stream_clearance": "1"}
    if roads:
        versions["road_clearance"] = "5"
    fallbacks = [f"{i}:{note}" for i, plate in enumerate(plates, 1) for note in plate.clearance.fallbacks]
    if fallbacks:
        versions["stream_clearance_fallback"] = ",".join(fallbacks)
    return versions


def _print_stages(answers):
    stages = {k: answers[k] for k in ("preparation", "lettering", "rasterizer") if k in answers}
    rasterize = None
    if stages:
        if len(stages) != 3 or "pipeline" not in answers or stages["rasterizer"] not in ("pdfium", "poppler"):
            raise ValueError("Incomplete or unsupported print stages")
        if stages["lettering"] == "compositor":
            stages["compositor"] = "2"
        if stages["rasterizer"] == "poppler":
            from .print.poppler import identity, raster as rasterize
            stages.update(identity())
    return stages, rasterize


def render_atlas(spec, atlas, output: Path, *, repair=None):
    """Render every sheet from the approved atlas, varying label placement only."""
    if spec.get("medium") == "web":
        require_web_workspace()
    family = atlas.get("family")
    if family not in (None, "overview", "series"):
        raise ValueError("Unknown atlas layout")
    overview = family == "overview"
    frame = LANDSCAPE if overview else PORTRAIT
    if (not atlas["pages"] or overview and len(atlas["pages"]) != 1
            or any(tuple(p.get("frame_pt", () if family else PORTRAIT)) != frame for p in atlas["pages"])):
        raise ValueError("Page geometry does not match the atlas family")
    size, hatch = LABEL_SIZE, False
    placement = "leaders" if family else "preferred"
    if "proposal" in atlas:
        proposal = atlas["proposal"]
        if not family or not isinstance(proposal, dict):
            raise ValueError("Missing proposal treatment or family")
        size, hatch = proposal.get("label_pt"), proposal.get("hatch")
        if type(size) is not int or size not in (11, 14) or type(hatch) is not bool:
            raise ValueError("Unsupported label size or woodland treatment")
        placement = "preferred"
    answers = atlas.get("proposal", {}).get("answers", {})
    clearance, roads = _clearance_options(spec, answers)
    insets = {}
    targets = []
    if repair is not None and "targets" in repair:
        targets = repair["targets"]
        if (set(repair) != {"placement", "base", "targets"} or spec["medium"] != "print"
                or "proposal" not in atlas or not spec["synthetic"] or not isinstance(targets, list)
                or not 1 <= len(targets) <= 2 or repair["base"] not in ("preferred", "alternates", "leaders")):
            raise ValueError("Unsupported targeted repair")
        used = {repair["base"]}
        for target in targets:
            if (not isinstance(target, dict) or set(target) != {"sheet", "feature", "action"}
                    or type(target["sheet"]) is not int or not 1 <= target["sheet"] <= len(atlas["pages"])
                    or target["action"] not in ("leaders", "alternates") or target["action"] in used):
                raise ValueError("Unsupported or repeated label repair")
            used.add(target["action"])
        if repair["placement"] != targets[-1]["action"]:
            raise ValueError("Target differs from the proposed placement")
        placement = repair["base"]
        repair = None
    if repair is not None and "insets" in repair:
        if (not answers.get("crossing_insets") or repair.get("placement") != "crossing_clearance"
                or not isinstance(repair["insets"], dict) or not repair["insets"]
                or set(repair["insets"]) - {"1", "2"}):
            raise ValueError("Unsupported inset repair")
        insets = repair["insets"]
        if answers.get("paired_insets"):
            from .print.crossings import validate_pair
            validate_pair(insets)
        repair = {k: v for k, v in repair.items() if k != "insets"}
    if repair is not None:
        allowed = ["alternates", "leaders"]
        if (answers.get("stream_review") is True and spec["medium"] == "print"
                and "water" in answers["needs"] and "imprint" not in answers):
            allowed.extend(["stream_labels", "stream_rings", "crossing_clearance"])
        if repair not in [{"placement": name} for name in allowed]:
            raise ValueError("Unsupported atlas repair")
        placement = repair["placement"]
    neutral = answers.get("imprint") == "neutral"
    edition = answers.get("edition")
    pipeline = answers.get("pipeline", "reportlab")
    if {"pipeline", "inks", "symbols"}.intersection(answers):
        if (answers.get("composition") not in ("folio", "frieze") or not neutral
                or spec["medium"] != "print" or edition not in EDITIONS
                or answers.get("pipeline") not in ("reportlab", "press")
                or answers.get("inks") not in ("standard", "alternative")
                or answers.get("symbols") not in ("round", "diamond")):
            raise ValueError("Incomplete or unsupported print treatment")
        from ..data.atlas import PROFILES
        from ..design.print_inks import palette as alternative
        profile = spec["style"]["profile_id"]
        expected = alternative(profile) if answers["inks"] == "alternative" else PROFILES[profile]
        if spec["style"]["palette"] != expected:
            raise ValueError("Palette differs from approved print treatment")
    stages, rasterize = _print_stages(answers)
    paper_class = Paper
    if "composition" in answers and pipeline == "reportlab":
        from .print.folio import FolioPaper
        from .print.frieze import FriezePaper
        layouts = {"folio": FolioPaper, "frieze": FriezePaper}
        if not edition or answers["composition"] not in layouts:
            raise ValueError("Expected a supported print composition and edition")
        paper_class = layouts[answers["composition"]]
    if "edition" in answers and (not neutral or spec["medium"] != "print" or not edition):
        raise ValueError("Print editions require a neutral print request")
    shore_width = 0.
    if pipeline == "press":
        from .print import press
        shore_width = press.shoreline_width(edition, answers["composition"])
        fonts = {"Strong": press.Font(press.font_names(edition)["Strong"])}
    elif edition:
        fonts = {key: Font(local_font(name)) for key, name in font_names(edition).items()}
    else:
        fonts = {role: typeface(role) for role in ("Title", "Sans", "Strong")}
    palette, title = spec["style"]["palette"], spec["title"]
    if hatch:
        palette = {**palette, "woodland-hatch": palette["stream"]}
    plates = [Plate(atlas["features"], page, fonts["Strong"], placement, size=size, hatch=hatch, stream_clearance=clearance,
                    road_clearance=roads, press_clearance=pipeline == "press", shore_width=shore_width,
                    preparation=answers.get("preparation", "atlas"), lettering=answers.get("lettering", "classic"))
              for page in atlas["pages"]]
    for target in targets:
        plates[target["sheet"] - 1].reposition(target["feature"], target["action"])
    if clearance:
        stages.update(_clearance_versions(plates, roads))
    if pipeline == "press":
        from importlib.metadata import version
        press.render(output, title, plates, palette, edition, answers["composition"], answers["symbols"],
                     rasterize=rasterize)
        dependencies = {k.replace(".", "-"): version(k) for k in ("pypdf", "pdfminer.six", "pypdfium2", "pillow")}
        return _versions({"atlas": "2", "press": "1", "shapely": shapely.__version__, **dependencies}, stages)
    if spec["medium"] == "print":
        sheets = Sheets(output/"atlas.pdf", title, fonts["Sans"], (666, 540) if overview else (450, 666),
                        neutral=neutral)
        for i, plate in enumerate(plates, 1):
            sheets.start()
            paper = paper_class(sheets, fonts, palette, 63 if i%2 else 36, edition)
            paper.open_stops = placement in ("stream_rings", "crossing_clearance")
            paper.stream_edge = placement == "crossing_clearance"
            paper.symbols = answers.get("symbols", "round")
            if str(i) in insets:
                from .print.crossings import resolve
                choice = insets[str(i)]
                if answers.get("paired_insets") and isinstance(choice, list):
                    paper.detail = [resolve(plate, choice[0]), resolve(plate, choice[1], additional=True)]
                else:
                    paper.detail = resolve(plate, choice)
            paper.sheet(title, plate, i, len(plates), neutral=neutral)
        sheets.save(rasterize=rasterize)
    elif spec["medium"] == "web":
        pages = []
        for plate in plates:
            canvas = Svg(palette)
            plate.draw(canvas)
            pages.append(dict(metres=plate.metres, stops=plate.stops, svg="".join(canvas.parts)))
        data = json.dumps(pages, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
        colors = ";".join(f"--{name}:{value}" for name, value in palette.items())
        w, h = frame
        html = TEMPLATE.read_text()
        styles = OVERVIEW_STYLE if overview else ""
        if size != LABEL_SIZE:
            styles += f".stop-label{{font-size:{size}px;stroke-width:4px}}"
        if hatch:
            styles += ("i.woodland{background:repeating-linear-gradient(45deg,var(--stream) 0 1px,"
                       "var(--woodland) 1px 6px)}")
        fields = dict(WIDTH=w, HEIGHT=h, CX=w//2, CY=h//2,
                      FAMILY="Route overview" if overview else "Route atlas",
                      STOPS="Stops along the route" if overview else "Stops on this sheet",
                      LABEL_FONT=b64encode(font_bytes("Strong")).decode(),
                      OVERVIEW=styles, COLORS=colors, PAGES=data,
                      ZOOM="(innerWidth<=740?2.7:2)" if overview else "2")
        for key, value in fields.items():
            html = html.replace(f"__{key}__", str(value))
        (output/"index.html").write_text(html.replace("__TITLE__", escape(title)))
    else:
        raise ValueError("Unsupported atlas medium")
    tools = {"atlas": "2" if family else "1", **pdf_versions(), "shapely": shapely.__version__}
    if not edition:
        tools["fonts"] = FONT_SET
    return _versions(tools, stages)


def _versions(tools, stages):
    if stages.get("rasterizer") == "poppler":
        del tools["pypdfium2"]
    return {**tools, **stages}
