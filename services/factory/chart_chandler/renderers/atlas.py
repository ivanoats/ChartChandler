"""Shared route atlas plate in typographic points, drawn as vector PDF or offline SVG."""
from base64 import b64encode
from dataclasses import dataclass
from html import escape
from math import ceil
import json
from pathlib import Path

import shapely
from shapely.geometry import LineString, Polygon, box

from ..contracts import ROOT
from .print.vector import Sheets, pdf_versions
from .typefaces import FONT_SET, font_bytes, typeface

PORTRAIT = (342, 468)
LANDSCAPE = (540, 342)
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

    @property
    def baseline(self):
        return self.y + 3.8 * (self.size / LABEL_SIZE)

    @property
    def bounds(self):
        half = 8 * (self.size / LABEL_SIZE)
        return self.x - 2, self.y - half, self.x + self.width + 2, self.y + half

    def conflicts(self, other):
        a, b, c, d = self.bounds
        e, f, g, h = other.bounds
        if a-4 < g and c+4 > e and b-1 < h and d+1 > f:
            return True
        for line, rect in ((self.leader, other.bounds), (other.leader, self.bounds)):
            if line and LineString(line).intersects(box(*rect)):
                return True
        return bool(self.leader and other.leader and
                    LineString(self.leader).intersects(LineString(other.leader)))


def _candidates(stop, width, stops, route, placement, frame, size):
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
        for label in preferred.values():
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

    if search(0):
        return chosen
    return preferred


class Plate:
    """Everything drawn in a map frame, including clipped multipart intersections."""
    def __init__(self, features, page, font, placement, *, size=LABEL_SIZE, hatch=False):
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
        route = shapely.MultiLineString([p for k, p in self.paths if k == "route"])
        roads = shapely.MultiLineString([p for k, p in self.paths if k == "road"])
        streams = water = None
        if "frame_pt" in page:
            streams = shapely.MultiLineString([p for k, p in self.paths if k == "stream"])
            water = shapely.union_all([Polygon(p) for k, p in self.paths if k == "water"])
        self.labels = _layout(self.stops, route, roads, font, placement, self.frame, streams, water, size)

    def draw(self, canvas):
        w, h = self.frame
        canvas.area([(0, 0), (w, 0), (w, h), (0, h)], "land")
        for kind, coords in self.paths:
            if kind in STROKES:
                if kind == "road":
                    canvas.line(coords, "ink", STROKES[kind] + .8)
                if kind == "route":
                    canvas.line(coords, "paper", STROKES[kind] + 2)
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


class Svg:
    def __init__(self, palette):
        self.palette = palette
        self.parts = []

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
    def __init__(self, page, fonts, palette, left):
        self.page = page
        self.fonts = fonts
        self.palette = {k: tuple(c/255 for c in bytes.fromhex(v[1:])) for k, v in palette.items()}
        self.left = left

    def offset(self, point):
        return (self.left+point[0], 92+point[1])

    def line(self, coords, key, width):
        self.page.draw_polyline([self.offset(p) for p in coords], color=self.palette[key],
                                width=width, line_join=1, close_path=False)

    def area(self, coords, key):
        self.page.draw_polyline([self.offset(p) for p in coords], fill=self.palette[key],
                                color=None, close_path=True)

    def text(self, x, y, text, size=9, font="Sans", right=False, fit=None):
        width = self.fonts[font].text_length(text, fontsize=size)
        if fit and width > fit:
            size *= fit/width
            width = fit
        self.page.text(self.left+x-(width if right else 0), y, text, self.fonts[font], size, self.palette["ink"])

    def stop(self, stop, label):
        x, y = self.offset(stop["point"])
        self.page.draw_circle((x, y), 4, color=self.palette["paper"], width=1.4, fill=self.palette["ink"])
        # A translucent backing preserves contrast across all palette treatments.
        a, b, c, d = label.bounds
        self.page.draw_rect((*self.offset((a, b+1)), *self.offset((c, d-1))),
                            color=None, fill=self.palette["paper"], fill_opacity=.86)
        self.text(label.x, 92+label.baseline, stop["name"], size=label.size, font="Strong")

    def sheet(self, title, plate, number, count):
        p, ink, paper = self.page, self.palette["ink"], self.palette["paper"]
        w, h = plate.frame
        p.draw_rect(p.rect, color=None, fill=paper)
        if plate.frame == LANDSCAPE:
            self.text(0, 44, "CHART CHANDLER    /    ROUTE OVERVIEW", 8, "Strong")
            self.text(w, 44, "TRAIL ENDPOINTS", 8, "Strong", True)
            self.text(0, 77, title, 25, "Title", fit=w/2-12)
            start, finish = min(plate.stops, key=lambda s:s["km"]), max(plate.stops, key=lambda s:s["km"])
            self.text(w, 77, f"{start['name']} to {finish['name']}", 11, "Strong", True, fit=w/2)
        else:
            self.text(0, 44, "CHART CHANDLER    /    ROUTE ATLAS", 8, "Strong")
            self.text(w, 44, f"SHEET   {number:02}   /   {count:02}", 8, "Strong", True)
            self.text(0, 77, title, 25, "Title", fit=w-70)
            # Overlapping page intervals show which part of the route this sheet covers.
            interval = 58 / (1 + .8*(count-1))
            for index in range(count):
                left = self.left+w-58+index*.8*interval
                p.draw_rect((left, 65, left+interval, 76), color=ink, width=.55,
                            fill=ink if number == index+1 else None)
        plate.draw(self)
        p.draw_rect((self.left, 92, self.left+w, 92+h), color=ink, width=.5)

        units = max(n for n in BARS if n/plate.metres <= 95)
        length = units/plate.metres
        self.line([(0, h+21), (length, h+21)], "ink", 2)
        for x in (0, length):
            self.line([(x, h+17), (x, h+22)], "ink", .85)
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
                p.draw_circle((self.left+x+6, h+135), 4, color=None, fill=ink)
            elif key in ("water", "woodland"):
                p.draw_rect((self.left+x, h+130, self.left+x+13, h+139), color=None, fill=self.palette[key])
                if plate.hatch and key == "woodland":
                    _hatch(self, box(x, h+38, x+13, h+47))
            else:
                if key == "road":
                    self.line([(x, h+43), (x+13, h+43)], "ink", STROKES[key]+.8)
                self.line([(x, h+43), (x+13, h+43)], key, STROKES[key])
            self.text(x+16, h+138, name, 9)
            x += advance + gap
        self.line([(0, h+55), (w, h+55)], "ink", .4)
        self.text(0, h+159, "Synthetic test data", 8, "Strong")
        self.text(w, h+159, "Fictional geography  /  Not for navigation", 8, right=True)


def render_atlas(spec, atlas, output: Path, *, repair=None):
    """Render every sheet from the approved atlas, varying label placement only."""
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
    if repair is not None:
        if repair not in ({"placement": "alternates"}, {"placement": "leaders"}):
            raise ValueError("Unsupported atlas repair")
        placement = repair["placement"]
    fonts = {role: typeface(role) for role in ("Title", "Sans", "Strong")}
    palette, title = spec["style"]["palette"], spec["title"]
    if hatch:
        palette = {**palette, "woodland-hatch": palette["stream"]}
    plates = [Plate(atlas["features"], page, fonts["Strong"], placement, size=size, hatch=hatch)
              for page in atlas["pages"]]
    if spec["medium"] == "print":
        sheets = Sheets(output/"atlas.pdf", title, fonts["Sans"], (666, 540) if overview else (450, 666))
        for i, plate in enumerate(plates, 1):
            sheets.start()
            Paper(sheets, fonts, palette, 63 if i%2 else 36).sheet(title, plate, i, len(plates))
        sheets.save()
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
    return {"atlas": "2" if family else "1", "fonts": FONT_SET, **pdf_versions(), "shapely": shapely.__version__}
