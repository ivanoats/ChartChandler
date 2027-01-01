"""A6. Inspect printed stop associations and the weight of the mapped walk and its key."""
from io import BytesIO
from math import ceil, dist, floor, isclose
from typing import NamedTuple

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from PIL import ImageChops, ImageDraw
from pypdf import PdfReader
from shapely import LineString, Point, Polygon, union_all

from ..pdf_support import raster
from . import holdout_ink as ink
from .atlas import require


STRONG = (ink.COLORS["route"], ink.WIDTHS["route"])
WEAK = ((.65, .54, .49), .85)
KEY = LineString([(30, 414), (54, 414)])


class Plate(NamedTuple):
    masks: dict
    nearby: dict
    route: LineString
    weak: bool

    def findings(self):
        if self.weak:
            return [("route", "hierarchy")]
        return [(name, "association") for name, dots in self.nearby.items() if len(dots) == 2]


def _nearest(mask, dots):
    """Require agreement between the center and edge of a direct name."""
    center = mask.centroid.distance
    edge = mask.distance
    a, b, c = sorted(dots, key=center)[:3]
    require(min(map(edge, dots)) > 4 and edge(a) <= 40, "Covered or distant stop")
    if center(b) - center(a) >= 15:
        require(all(edge(p) - edge(a) >= 12 for p in dots if p != a), "Weak label edge margin")
        return {a}
    require(center(b) - center(a) <= 2 and abs(edge(b) - edge(a)) <= 2
            and edge(b) <= 40 and center(c) - center(b) >= 15
            and all(edge(p) - max(edge(a), edge(b)) >= 12 for p in dots if p not in (a, b)),
            "Expected an isolated two-stop tie")
    return {a, b}


def _network(paths, role, key, styles):
    strokes = []
    for mark in paths:
        if not mark["stroke"]:
            continue
        style = mark["stroking_color"], mark["linewidth"]
        if any(style[0] == rgb or style[1] == width for rgb, width in styles):
            require(style in styles, f"Unexpected {role} ink or width")
            strokes.append((LineString(mark["pts"]), style))
    require(len(strokes) == 2 and strokes[1][0].equals(key) and strokes[0][1] == strokes[1][1],
            f"Missing or inconsistent {role} or key")
    line, style = strokes[0]
    require(ink.FRAME.covers(line) and line.length >= 200, f"Insufficient mapped {role}")
    return line, style


def _geography(page, masks, dots):
    paths = page.curves + page.lines
    route, style = _network(paths, "route", KEY, (STRONG, WEAK))
    require(all(route.distance(dot) < .01 for dot in dots), "Walk misses a stop")
    lake = union_all([Polygon(c["pts"]) for c in page.curves
                      if c["fill"] and c["non_stroking_color"] == ink.COLORS["water"]])
    require(lake.is_valid and not lake.is_empty, "Missing or invalid water")
    layers = [(lake, 0), (route, 2.5)]  # Include the 5 pt route casing.
    for role, x in (("road", 153), ("stream", 233)):
        key = LineString([(x, 414), (x + 24, 414)])
        width = ink.WIDTHS[role]
        line, _ = _network(paths, role, key, [(ink.COLORS[role], width)])
        layers.append((line, width / 2))
    require(all(mask.distance(line) > radius for line, radius in layers for mask in masks.values()),
            "Label covers mapped geography")
    return route, style == WEAK


def _read(pdf):
    try:
        doc = pdfplumber.open(BytesIO(pdf))
    except PdfminerException as error:
        raise ValueError("Unreadable visual plate") from error
    with doc:
        require(len(doc.pages) == 1, "Expected one sheet")
        page = doc.pages[0]
        masks = ink._labels(page)
        dots = [Point(c["x0"] + 4, c["top"] + 4) for c in page.curves
                if c["fill"] and isclose(c["width"], 8, abs_tol=.01) and isclose(c["height"], 8, abs_tol=.01)]
        require(len(masks) == len(dots) == len(set(dots)) == 5, "Expected five labeled stops")
        nearby = {name: _nearest(mask, dots) for name, mask in masks.items()}
        require(len(set.union(*nearby.values())) == 5, "Shared or unassigned stop")
        route, weak = _geography(page, masks, dots)
        require(weak + sum(len(v) == 2 for v in nearby.values()) <= 1, "Multiple faults")
        return Plate(masks, nearby, route, weak)


def names(pdf: bytes) -> list[str]:
    return sorted(_read(pdf).masks)


def detect(pdf: bytes) -> list[tuple[str, str]]:
    """Vector baseline for this family only. No companion, answer key or seed."""
    return _read(pdf).findings()


def _moved(original, changed, before, after):
    delta = ImageChops.difference(before, after)
    for mask, present, absent in ((original, before, after), (changed, after, before)):
        left, top, right, bottom = ink._pixels(mask)
        rect = (floor(left)-1, floor(top)-1, ceil(right)+1, ceil(bottom)+1)
        delta.paste(0, rect)
        # Require actual dark lettering to leave one backing and enter the other.
        p, q = (image.crop(rect).convert("L").get_flattened_data() for image in (present, absent))
        require(sum(a < 100 and b > 160 for a, b in zip(p, q, strict=True)) > 50, "Invisible label move")
    require(delta.getbbox() is None, "Pixel change outside the moved name")


def _restyle(clean, altered):
    ops = [PdfReader(BytesIO(raw)).pages[0].get_contents().operations for raw in (clean, altered)]
    changes = [(a, b) for a, b in zip(*ops, strict=True) if a != b]
    expected = [((list(STRONG[0]), b"RG"), (list(WEAK[0]), b"RG")),
                (([STRONG[1]], b"w"), ([WEAK[1]], b"w"))]
    require(changes == expected * 2, "Expected only the route and key style to change")


def _weakened(route, before, after):
    delta = ImageChops.difference(before, after)
    draw = ImageDraw.Draw(delta)
    for line in (route, KEY):
        points = [(round(x * ink.PIXELS_PER_PT), round(y * ink.PIXELS_PER_PT)) for x, y in line.coords]
        # Erase the 5-pixel strong stroke plus antialiasing and rounding.
        draw.line(points, fill=0, width=9, joint="curve")
        for x, y in points:
            draw.ellipse((x-4, y-4, x+4, y+4), fill=0)
        # Sample each central pixel along the horizontal key or mapped route.
        count = ceil(line.length * ink.PIXELS_PER_PT)
        samples = [line.interpolate(i / ink.PIXELS_PER_PT) for i in range(count)]
        pixels = [(int(p.x * ink.PIXELS_PER_PT), int(p.y * ink.PIXELS_PER_PT)) for p in samples]
        red, muted = [tuple(round(v * 255) for v in rgb) for rgb, _ in (STRONG, WEAK)]
        visible = sum(ink._matches(before.getpixel(p), red)
                      and dist(after.getpixel(p), muted) <= 50 for p in pixels)
        require(visible >= count / 2, "No visible contrast reduction on route or key")
    require(delta.getbbox() is None, "Pixel change outside route and key")


def verify(clean: bytes, altered: bytes, kind: str) -> str:
    """Identify one controlled difference from the printed artifacts."""
    require(kind in ("association", "hierarchy"), "Unknown defect class")
    old, new = _read(clean), _read(altered)
    require(not old.findings() and old.masks.keys() == new.masks.keys(), "Contaminated or mismatched control")
    findings = new.findings()
    require(len(findings) == 1 and findings[0][1] == kind, "Expected one matching defect")
    name = findings[0][0]
    before, after = (raster(pdf, 0, ink.DPI) for pdf in (clean, altered))
    require(before.size == after.size == (1240, 898), "Unexpected image dimensions")
    if kind == "association":
        ink._translation(clean, altered)
        require(old.nearby[name] < new.nearby[name], "Tie excludes the intended stop")
        _moved(old.masks[name], new.masks[name], before, after)
    else:
        _restyle(clean, altered)
        _weakened(old.route, before, after)
    return name
