"""Independent measurements for the engineering grid and WGS84 print fixtures."""
from contextlib import closing
import math
import re
import sqlite3
import struct

from PIL import Image
from pyproj import CRS
from . import pdf as proof
from pypdf import PdfReader
from shapely import from_wkb


def _open(path):
    return closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro&immutable=1", uri=True))


def crs(path, expected):
    with _open(path) as db:
        rows = db.execute("""
            SELECT g.table_name, g.srs_id, s.definition FROM gpkg_geometry_columns g
            JOIN gpkg_spatial_ref_sys s USING(srs_id)
            JOIN gpkg_contents c USING(table_name,srs_id)
        """).fetchall()
        if {name for name, *_ in rows} != {"route", "points"} or len(set(r[1] for r in rows)) != 1:
            raise ValueError("missing or inconsistent GeoPackage layers")
        definition = CRS.from_wkt(rows[0][2])
        if expected == "EPSG:3395":
            if not definition.equals(CRS.from_epsg(3395)):
                raise ValueError("expected EPSG:3395 in both layers")
        elif not (definition.is_engineering and len(definition.axis_info) == 2
                and [a.direction for a in definition.axis_info] == ["east", "north"]
                and all(a.unit_conversion_factor == 1 for a in definition.axis_info)):
            raise ValueError("expected engineering CRS with east/north metre axes")
    return f" / {definition.name} (m)"


def _geometry(blob, srs):
    # GeoPackageBinary header. Skip the optional envelope and decode standard WKB.
    if blob[:3] != b"GP\x00" or blob[3] & 0xF0:
        raise ValueError("invalid or empty geometry")
    endian = "<" if blob[3] & 1 else ">"
    if struct.unpack_from(endian + "i", blob, 4)[0] != srs:
        raise ValueError("SRS header mismatch")
    offset = 8 + (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7]
    return from_wkb(blob[offset:])


def coordinates(path):
    points = {}
    with _open(path) as db:
        for table, kind in [("route", "LineString"), ("points", "Point")]:
            column, srs = db.execute(
                "SELECT column_name,srs_id FROM gpkg_geometry_columns WHERE table_name=?", (table,)
            ).fetchone()
            if not re.fullmatch(r"[a-zA-Z_]\w*", column):
                raise ValueError("invalid geometry column")
            for key, blob in db.execute(f'SELECT id,"{column}" FROM "{table}"'):
                geometry = _geometry(blob, srs)
                if (kind != geometry.geom_type or not geometry.is_valid
                        or (key == "route") != (table == "route")):
                    raise ValueError("unexpected feature geometry")
                if key in points:
                    raise ValueError("duplicate feature ID")
                points[key] = list(geometry.coords)
    return points


def features(path, oracle, tolerance):
    route = oracle["route"]
    expected = {"route": route, "route-start": [route[0]], "route-end": [route[-1]]}
    observed = coordinates(path)
    if observed.keys() != expected.keys():
        raise ValueError(f"unexpected or missing features {sorted(observed.keys() ^ expected.keys())}")
    for key, points in observed.items():
        for point, control in zip(points, expected[key], strict=True):
            if not math.dist(point, control) <= tolerance:
                raise ValueError(f"{key} displaced from {control}")
    return "Both stops and all route vertices match"


def _page(p, unit):
    return tuple((p[key] + p["bleed_in"] * 2) * unit for key in ("trim_width_in", "trim_height_in"))


def boxes(path, p):
    width, height = _page(p, 72)
    b = p["bleed_in"] * 72
    full = (0, 0, width, height)
    trim = (b, b, width - b, height - b)
    with path.open("rb") as stream:
        page, = PdfReader(stream).pages
        if page.rotation or page.user_unit != 1:
            raise ValueError("nonstandard page transform")
        for key, expected in [("/MediaBox", full), ("/TrimBox", trim), ("/BleedBox", full),
                              ("/CropBox", full)]:
            if key == "/CropBox" and key not in page:
                continue
            actual = tuple(map(float, page[key]))
            if not all(abs(a - b) <= .5 for a, b in zip(actual, expected, strict=True)):
                raise ValueError(f"{key} {actual} outside {expected}")
    return f"full {full}, trim {trim} pt"


def raster(path, p):
    dpi = p["dpi"]
    target = _page(p, dpi)
    with Image.open(path, formats=["PNG"]) as image:
        if not all(0 <= n - t <= 1 for n, t in zip(image.size, target)):
            raise ValueError(f"decoded bounds {image.size}, expected {target}")
        reported = image.info.get("dpi", ())
        if len(reported) != 2 or not all(abs(n - dpi) <= .1 for n in reported):
            raise ValueError(f"PNG resolution {reported}, expected {dpi}")
        image.load()
        low, high = image.convert("L").getextrema()
        if low == high:
            raise ValueError("blank image")
        return f"{image.size} px, {reported} dpi"


def layout(path, p, title, labels=("start", "end")):
    width, height = _page(p, 72)
    edge = (p["bleed_in"] + p["other_safe_in"]) * 72
    binding = (p["bleed_in"] + p["binding_safe_in"]) * 72
    if p["binding_side"] not in ("left", "right"):
        raise ValueError("binding side required")
    left, right = (binding, edge) if p["binding_side"] == "left" else (edge, binding)
    with proof.open(path) as doc:
        words = doc[0].get_text("words")
    visible = " ".join(w[4] for w in words).lower()
    if not all(label in visible for label in [*labels, title.lower()]):
        raise ValueError("required title or endpoint text missing")
    for x0, y0, x1, y1, word, *_ in words:
        if not (left <= x0 < x1 <= width - right and edge <= y0 < y1 <= height - edge):
            raise ValueError(f"unsafe text bounds {word!r} at {(x0, y0, x1, y1)}")
    return f"{len(words)} words clear of {p['binding_side']} binding and trim"


def _scale_label(page, scale):
    claims = re.findall(r"\b1\s*:\s*([\d,]+)", page.get_text())
    if not claims or any(int(c.replace(",", "")) != scale for c in claims):
        raise ValueError(f"unexpected scale labels {claims}")


def scale(path, oracle, p):
    # Compare the vector marks against independent controls in page points.
    width, height = _page(p, 72)
    shift = (p["binding_safe_in"] - p["other_safe_in"]) * 36
    cx = width / 2 + (shift if p["binding_side"] == "left" else -shift)
    unit = 72 / .0254 / oracle["scale"]
    west, south, east, north = oracle["extent"]
    start, middle, end = [
        (cx + (x - (west + east) / 2) * unit, height / 2 + ((north + south) / 2 - y) * unit)
        for x, y in oracle["route"]
    ]
    with proof.open(path) as doc:
        page = doc[0]
        _scale_label(page, oracle["scale"])
        strokes = [drawing for drawing in page.get_drawings() if drawing.get("stroke_opacity")]
        frame = (cx - (east - west) * unit / 2, height / 2 - (north - south) * unit / 2,
                 cx + (east - west) * unit / 2, height / 2 + (north - south) * unit / 2)
        if not any(max(abs(a - b) for a, b in zip(d["rect"], frame)) <= unit for d in strokes):
            raise ValueError("map frame inconsistent with extent and scale")
        for control in [start, end]:
            if not any(2 <= rect.width <= 24 and 2 <= rect.height <= 24 and
                       math.dist(((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2), control) <= unit
                       for rect in (d["rect"] for d in strokes)):
                raise ValueError("misplaced or missing essential symbol")
        for drawing in strokes:
            lines = [item for item in drawing["items"] if item[0] == "l"]
            if not lines:
                continue
            a, b = lines[0][1], lines[-1][2]
            if (len(lines) == 2 and math.dist(a, start) <= unit and math.dist(b, end) <= unit
                    and all(math.dist(pt, middle) <= unit for pt in [lines[0][2], lines[1][1]])):
                return f"{math.dist(a,b):.2f} pt between endpoints, scale 1:{oracle['scale']}"
    raise ValueError("vector route missing or displaced from scale controls")


def seam(left, right, oracle, p, title):
    """Intersect the plotted vectors with the measured frame on each sheet."""
    unit = 72 / .0254 / oracle["scale"]
    width, height = _page(p, 72)
    shift = (p["binding_safe_in"] - p["other_safe_in"]) * 36
    west, south, east, north = oracle["extent"]
    crossings = []
    symbols = []
    for path, binding, label, direction in [(left, "right", "start", 1), (right, "left", "end", -1)]:
        boxes(path, p)
        layout(path, {**p, "binding_side": binding}, title, (label,))
        with proof.open(path) as pdf:
            page = pdf[0]
            _scale_label(page, oracle["scale"])
            strokes = [d for d in page.get_drawings() if d.get("stroke_opacity")]
            frame, = [d["rect"] for d in strokes if abs(d["rect"].width - (east - west) / 2 * unit) <= unit
                      and abs(d["rect"].height - (north - south) * unit) <= unit]
            cx, cy = width / 2 - direction * shift, height / 2
            if math.dist(((frame.x0 + frame.x1) / 2, (frame.y0 + frame.y1) / 2), (cx, cy)) > unit:
                raise ValueError("misplaced map frame")
            x = frame.x1 if direction == 1 else frame.x0
            intersections = []
            for stroke in strokes:
                if stroke["rect"].height < unit or stroke["rect"].width < unit:
                    continue
                for segment in stroke["items"]:
                    if segment[0] != "l":
                        continue
                    a, b = segment[1:]
                    if a.x <= x < b.x:
                        y = a.y + (x - a.x) * (b.y - a.y) / (b.x - a.x)
                        intersections.append(south + (frame.y1 - y) / unit)
                        symbols.append((stroke["color"], stroke["width"]))
            value, = intersections
            crossings.append(value)
    if (any(abs(y - oracle["seam"][1]) > 1 for y in crossings)
            or abs(crossings[0] - crossings[1]) > 1 or symbols[0] != symbols[1]):
        raise ValueError(f"discontinuous route or symbol at seam {crossings}")
    return f"Shared x={oracle['seam'][0]:.2f} m, crossings at {crossings[0]:.2f} and {crossings[1]:.2f} m"
