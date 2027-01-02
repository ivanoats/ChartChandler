"""Direct PDF press for neutral synthetic map sheets.

The planner supplies clipped linework and label positions in points. This
backend owns its typography, drawing sequence, PDF objects and page furniture.
It uses the PDF standard fonts with WinAnsi encoding, without embedding local
font files. The caller selects a rasterizer independently of the PDF writer.
"""
from math import ceil, isfinite

import shapely
from pdfminer.fontmetrics import FONT_METRICS
from pypdf import PdfWriter
from pypdf.generic import (DecodedStreamObject, DictionaryObject, FloatObject,
                           NameObject, RectangleObject)
from shapely.geometry import LineString, Polygon, box

from ...pdf_support import raster


_FACES = {
    "field": ("Helvetica-Bold", "Helvetica", "Helvetica-Bold"),
    "classic": ("Times-Italic", "Times-Roman", "Times-Bold"),
    "transit": ("Courier-Bold", "Helvetica", "Helvetica-Bold"),
    "alpine": ("Helvetica-BoldOblique", "Helvetica", "Helvetica-BoldOblique"),
}
# Trail outline, stop aperture and neatline, in page points.
_WEIGHTS = {"field": (4.5, 0, .5), "classic": (5.5, 1.6, .4),
            "transit": (6, 2.4, 1.5), "alpine": (5, 1.2, .75)}


def shoreline_width(edition, composition):
    """Width of colored shoreline ink, shared by the map, key and placement search."""
    if composition == "folio":
        return .8
    return .55 if edition == "classic" else 0.


def font_names(edition):
    if edition not in _FACES:
        raise ValueError("Unknown press edition")
    return dict(zip(("Title", "Sans", "Strong"), _FACES[edition], strict=True))


class Font:
    def __init__(self, name):
        self.name = name
        self.widths = FONT_METRICS[name][1]

    def text_length(self, text, fontsize):
        try:
            text.encode("cp1252")
            return fontsize * sum(self.widths[c] for c in text) / 1000
        except (KeyError, UnicodeEncodeError) as exc:
            raise ValueError("Unrepresentable standard PDF font text") from exc


def _dict(**fields):
    return DictionaryObject({NameObject("/" + k): v for k, v in fields.items()})


def _resources(fonts):
    faces = {key: _dict(Type=NameObject("/Font"), Subtype=NameObject("/Type1"),
                        BaseFont=NameObject("/" + font.name), Encoding=NameObject("/WinAnsiEncoding"))
             for key, font in fonts.items()}
    return _dict(Font=_dict(**faces),
                 ExtGState=_dict(Trees=_dict(CA=FloatObject(.4)),
                                 Wash=_dict(ca=FloatObject(.86))))


def _number(x):
    if not isfinite(x):
        raise ValueError("Non-finite PDF coordinate")
    return f"{x:.6f}".rstrip("0").rstrip(".")


class _Page:
    """Serialize one isolated PDF content stream in map-frame coordinates."""

    def __init__(self, plate, fonts, palette, edition, composition, symbols, number):
        self.plate, self.fonts = plate, fonts
        self.folio = composition == "folio"
        self.shore_width = shoreline_width(edition, composition)
        self.edition, self.symbols = edition, symbols
        self.casing, self.aperture, self.border = _WEIGHTS[edition]
        self.w, self.h = plate.frame
        self.width, self.height = {(540, 342): (666, 540), (342, 468): (450, 666)}[plate.frame]
        self.left = 63 if number % 2 else 36
        self.top = 56 if self.folio else 128
        self.base = self.height - self.top
        self.color = {role: " ".join(_number(c/255) for c in bytes.fromhex(value[1:]))
                      for role, value in palette.items()}
        self.ops = ["1 j"]

    def point(self, x, y):
        return _number(self.left+x) + " " + _number(self.base-y)

    def path(self, coords, close=False):
        first, *rest = coords
        return self.point(*first) + " m " + "".join(self.point(*p) + " l " for p in rest) + ("h" if close else "")

    def mark(self, path, stroke=None, width=1, fill=None, *, state="", dash=None):
        # Restrict opacity and dash state to the one feature that needs it.
        op = ["q", state]
        if stroke:
            op += [self.color[stroke], "RG", _number(width), "w"]
        if fill:
            op += [self.color[fill], "rg"]
        if dash:
            pattern, phase = dash
            op += [pattern, _number(phase), "d"]
        op += [path, "B" if stroke and fill else "S" if stroke else "f", "Q"]
        self.ops.append(" ".join(op))

    def rect(self, x, y, w, h, *args, **kwargs):
        self.mark(f"{self.point(x, y+h)} {_number(w)} {_number(h)} re", *args, **kwargs)

    def line(self, coords, color="ink", width=1, **kwargs):
        self.mark(self.path(coords), color, width, **kwargs)

    def text(self, x, y, label, size=9, face="Sans", *, right=False, limit=None, ink="ink"):
        length = self.fonts[face].text_length(label, size)
        if limit and length > limit:
            size *= limit/length
            length = limit
        origin = self.point(x-length if right else x, y)
        # Hex strings avoid interpreting delimiters in a stop name as operators.
        encoded = label.encode("cp1252").hex()
        self.ops.append(f"BT /{face} {_number(size)} Tf {self.color[ink]} rg {origin} Td <{encoded}> Tj ET")

    def marker(self, x, y, key=False):
        for r, fill in ((4, "ink"), (self.aperture, "paper")):
            if not r:
                continue
            if self.symbols == "diamond":
                shape = self.path([(x, y-r), (x+r, y), (x, y+r), (x-r, y), (x, y-r)], True)
            else:
                # Four cubic arcs with tangent handles at a quarter turn.
                shape = self.point(x, y-r) + " m"
                for a, b in ((0, -r), (r, 0), (0, r), (-r, 0)):
                    k = .55228474983
                    shape += (" " + self.point(x+a-k*b, y+b+k*a) + " " +
                              self.point(x-b+k*a, y+a+k*b) + " " + self.point(x-b, y+a) + " c")
                shape += " h"
            # Paint diamond ink over its outer halo to preserve its aperture.
            halo = r == 4 and not key
            if halo and self.symbols == "diamond":
                self.mark(shape, "paper", 1.4)
                halo = False
            self.mark(shape, "paper" if halo else None, 1.4, fill)

    def linear(self, kind, coords, phase=0):
        path = self.path(coords)
        if kind == "route":
            self.mark(path, "paper", self.casing)
            if self.edition == "transit":
                self.mark(path, "ink", 5.25)
                self.mark(path, "paper", 4.2)
            self.mark(path, "route", 2.5)
            if self.edition == "classic":
                self.mark(path, "paper", .55, dash=("[2 2.5]", phase))
        elif kind == "road":
            self.mark(path, "ink", 2.75 if self.folio else 2.3)
            self.mark(path, "road", 1.5)
        elif kind == "stream":
            if not self.folio:
                self.mark(path, "paper", 2.15)
            self.mark(path, "stream", 1.1)
        elif kind == "contour":
            dash = ("[3 1.5]", phase) if self.symbols == "diamond" else None
            self.mark(path, "contour", .4, dash=dash)
        else:
            raise ValueError("Unknown press line role")

    def tree(self, x, y):
        for dx, dy, peak in ((1.5, 0, -2), (2, 2, -.5)):
            self.line([(x-dx, y+dy), (x, y+peak), (x+dx, y+dy)],
                      width=.65, state="/Trees gs")

    def woodland(self, region, *, key=False):
        if self.edition == "alpine":
            if key:
                self.tree(region.centroid.x, region.centroid.y)
            else:
                ox, oy = self.plate.tree_origin
                mask = region.buffer(-2.6)
                shapely.prepare(mask)
                for i in range(ceil(self.w/15)):
                    for j in range(ceil(self.h/15)):
                        x, y = ox + 15*i, oy + 15*j
                        if shapely.contains_xy(mask, x, y):
                            self.tree(x, y)
        if self.plate.hatch:
            offset = 0 if key else self.plate.phase
            x0, y0, x1, y1 = region.bounds
            for n in range(ceil((x0+y0-offset)/8), ceil((x1+y1-offset)/8)):
                base = offset + n*8
                line = LineString([(x0, base-x0), (x1, base-x1)])
                for segment in shapely.get_parts(line.intersection(region)):
                    if segment.length:
                        self.line(segment.coords, "stream", .35)

    def water(self, coords):
        if not self.folio:
            if self.shore_width:
                self.line(coords, "stream", self.shore_width)
            return
        # Leave clipped frame edges open. Only the original banks get a rim.
        for a, b in zip(coords, coords[1:]):
            if any(abs(a[i]-edge) < .001 and abs(b[i]-edge) < .001
                   for i, edge in ((0, 0), (0, self.w), (1, 0), (1, self.h))):
                continue
            path = self.path([a, b])
            self.mark(path, "paper", 2.8)
            self.mark(path, "stream", self.shore_width)

    def map(self):
        self.rect(0, 0, self.w, self.h, fill="land")
        for kind, pts in self.plate.paths:
            if kind in ("woodland", "water"):
                self.mark(self.path(pts, True), fill=kind)
                if kind == "woodland":
                    self.woodland(Polygon(pts))
                else:
                    self.water(pts)
            else:
                phase = 0
                if kind == "route":
                    phase = self.plate.trail_phase[pts[0]]
                if kind == "contour" and self.symbols == "diamond":
                    phase = self.plate.contour_phase[pts[0]]
                self.linear(kind, pts, phase)
        for label in self.plate.labels.values():
            if label.leader:
                self.line(label.leader, "paper", 2.25)
                self.line(label.leader, width=.75)
        for stop in self.plate.stops:
            self.marker(*stop["point"])
            label = self.plate.labels[stop["id"]]
            self.caption(label, stop["name"])
        self.rect(0, 0, self.w, self.h, "ink", self.border)

    def caption(self, label, name):
        from ..atlas import Label

        if isinstance(label, Label):
            backings = label.backings
        else:
            x, y, u, v = label.bounds
            backings = ((x, y+1, u, v-1),)
        enclosed = self.edition == "transit"
        for x, y, u, v in backings:
            self.rect(x, y, u-x, v-y, "ink" if enclosed else None, .45, "paper",
                      state="" if enclosed else "/Wash gs")
            if not self.folio and not enclosed:
                self.line([(x, v), (u, v)], width=.45)
        if isinstance(label, Label) and label.rows:
            for (word, width), shift in zip(label.rows, (-label.spread, label.spread), strict=True):
                self.text(label.row_x(width), label.baseline+shift, word, label.size, "Strong")
        else:
            self.text(label.x, label.baseline, name, label.size, "Strong")

    def key(self):
        roles = dict(route="Trail", stop="Stop", road="Road", stream="Stream",
                     contour="Contour", water="Water", woodland="Woodland")
        lengths = [self.fonts["Sans"].text_length(name, 9)+16 for name in roles.values()]
        gap = (self.w-sum(lengths))/6
        for i, (kind, name) in enumerate(roles.items()):
            if self.folio:
                x = self.w - (72 if i % 2 or i == 6 else 144)
                y = self.h + 20 + 16*(i//2)
            else:
                x, y = sum(lengths[:i]) + gap*i, -18
            if kind == "stop":
                self.marker(x+(6.5 if self.folio else 6), y, key=True)
            elif kind in ("water", "woodland"):
                top = y-(4.5 if self.folio else 5)
                rim = kind == "water" and self.shore_width
                self.rect(x, top, 13, 9, "stream" if rim else None, self.shore_width, kind)
                if kind == "woodland":
                    self.woodland(box(x, top, x+13, top+9), key=True)
            else:
                self.linear(kind, [(x, y), (x+13, y)])
            self.text(x+(17 if self.folio else 16), y+3, name, limit=55)

    def scales(self):
        unit = max(u for u in (100, 200, 500, 1000, 2000, 5000) if u / self.plate.metres <= 95)
        length = unit / self.plate.metres
        y = self.h+67 if self.folio else -46
        self.line([(0, y), (length, y)], width=2)
        for n in range(5):
            x = n*length/4
            self.line([(x, y-5 if n%2 == 0 else y-2), (x, y+2)], width=.85)
        self.text(length+6, y+3, f"{unit} m", 9, "Strong")
        self.text(0 if self.folio else self.w/2-17, y-11 if self.folio else y+3,
                  f"1:{self.plate.scale:,}", 10, "Strong")
        if not self.folio:
            intervals = int(self.w/length)
            intervals -= 1-intervals%2
            for n in range(intervals):
                x = self.w/2+(n-intervals/2)*length
                for y in (-4, self.h+2):
                    self.rect(x, y, length, 2, "ink", .45, "ink" if n%2 == 0 else None)

    def furniture(self, title, number, count):
        if self.w == 540:
            stops = sorted(self.plate.stops, key=lambda stop: stop["km"])
            locator = stops[0]["name"] + " to " + stops[-1]["name"]
        elif self.folio:
            locator = f"Sheet {number:02} of {count:02}"
        else:
            locator = f"SHEET {number:02} / {count:02}"

        if self.folio:
            self.text(0, -10, locator, 10, "Strong", limit=self.w-105)
            self.text(0, self.h+36, title, 30, "Title", limit=self.w-176)
            self.line([(self.w-160, self.h+14), (self.w-160, self.h+75)], width=.5)
            self.line([(0, self.h+86), (self.w, self.h+86)], width=.6)
            north = -10
        else:
            self.rect(0, -92, self.w, 32, fill="ink")
            self.text(9, -70, title, 21, "Title", limit=self.w*.54, ink="paper")
            self.text(self.w-9, -72, locator, 10, "Strong", right=True, ink="paper", limit=self.w*.39)
            self.line([(0, -33), (self.w, -33)], width=.45)
            north = -43
        self.text(self.w-15, north, "Grid north up", right=True)
        x = self.w-5
        self.mark(self.path([(x, north-9), (x+4, north+1), (x, north-2), (x-4, north+1)], True), fill="ink")
        self.scales()
        self.key()
        foot = self.h + (159 if self.folio else 152) - self.top
        self.text(0, foot, "Synthetic test data", 8, "Strong")
        self.text(self.w, foot, "Fictional geography / Not for navigation", 8, right=True)

    def content(self, title, number, count):
        self.rect(-self.left, -self.top, self.width, self.height, fill="paper")
        self.map()
        self.furniture(title, number, count)
        return "\n".join(self.ops).encode("ascii")


def render(output, title, plates, palette, edition, composition, symbols, *, rasterize=None):
    """Write a deterministic neutral PDF and 300 dpi page rasters."""
    if composition not in {"folio", "frieze"} or symbols not in {"round", "diamond"}:
        raise ValueError("Unsupported press treatment")
    if not plates or any(p.frame != plates[0].frame for p in plates):
        raise ValueError("Expected one or more equal map frames")
    fonts = {key: Font(name) for key, name in font_names(edition).items()}
    writer = PdfWriter()
    writer.pdf_header = "%PDF-1.4"
    writer.add_metadata({"/Producer": "", "/Title": title})
    for n, plate in enumerate(plates, 1):
        drawing = _Page(plate, fonts, palette, edition, composition, symbols, n)
        width, height = drawing.width, drawing.height
        page = writer.add_blank_page(width=width, height=height)
        page.trimbox = RectangleObject((9, 9, width-9, height-9))
        page.bleedbox = RectangleObject((0, 0, width, height))
        page[NameObject("/Resources")] = _resources(fonts)
        stream = DecodedStreamObject()
        stream.set_data(drawing.content(title, n, len(plates)))
        page.replace_contents(stream.flate_encode())
    path = output / "atlas.pdf"
    writer.write(path)
    pdf = path.read_bytes()
    for index in range(len(plates)):
        image = (rasterize or raster)(pdf, index, 300)
        image.save(output / f"page-{index+1:02}.png", dpi=(300, 300))
