"""A6. Locate sustained line competition from the printed walking guide alone."""
from collections import Counter
from io import BytesIO
from itertools import groupby, pairwise
from math import dist
from typing import NamedTuple

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from PIL import ImageChops
from pypdf import PdfReader, PdfWriter
from shapely import LineString, Point, Polygon, distance, line_interpolate_point
from shapely.ops import substring

from ..pdf_support import raster
from .atlas import require
from .holdout_ink import COLORS, DPI, FRAME, WIDTHS, _anchors, _box, _labels
from .visual_ink import _nearest


KINDS = ("road", "stream")
WEIGHTS = {**WIDTHS, "route": 1.9, "casing": 4}
PALETTE = {**COLORS, "casing": (.995, .985, .95)}
CAPTION = "Walking route Road Stream Lake Fictional terrain / Not for navigation"


def _paths(page, role):
    """Recognize networks and their fixed swatches by both ink and weight."""
    color, width = PALETTE[role], WEIGHTS[role]
    strokes = []
    for mark in page.curves + page.lines:
        if not mark["stroke"] or (mark["stroking_color"] != color and mark["linewidth"] != width):
            continue
        require(mark["stroking_color"] == color and mark["linewidth"] == width and not mark["dash"]
                and not mark["fill"], f"Unexpected {role} stroke")
        strokes.append(LineString(mark["pts"]))
    if role != "casing":
        x = {"route": 30, "road": 153, "stream": 233}[role]
        sample = LineString([(x, 414), (x + 24, 414)])
        require(strokes and strokes.pop().equals(sample), "Incorrect legend swatch")
    require(strokes and all(FRAME.covers(line) for line in strokes), "Missing or out-of-frame network")
    return strokes


def _stops(page):
    masks = _labels(page)
    points = _anchors(page, masks)
    require(len(points) == 5 and all(_nearest(masks[k], points.values()) == {p} for k, p in points.items()),
            "Expected five directly associated names")
    return sorted(points.items(), key=lambda item: item[1].x), masks


def _check_backdrop(page, masks, route, groups):
    require(page.crop((0, 393, 620, 449)).extract_text() == CAPTION, "Incorrect legend text")
    swatches = [r for r in page.rects if r["fill"] and r["non_stroking_color"] == COLORS["water"]]
    require(len(swatches) == 1 and _box(swatches[0]).bounds == (325, 409, 343, 419), "Incorrect lake key")
    lakes = [Polygon(c["pts"]) for c in page.curves if c["fill"] and c["non_stroking_color"] == COLORS["water"]]
    require(len(lakes) == 1 and lakes[0].is_valid and FRAME.covers(lakes[0]), "Invalid lake")
    require(_paths(page, "casing") == [route], "Missing route casing")
    features = [(route, 2), (lakes[0], 0)]
    for kind, lines in groups.items():
        require(len(lines) >= 2, "Missing competition paths")
        features.extend((line, WEIGHTS[kind] / 2) for line in lines)
    require(all(mask.distance(geom) > radius for geom, radius in features for mask in masks.values()),
            "Covered map feature")


def _legs(stops, route):
    require(route.is_simple and all(a[0] <= b[0] for a, b in pairwise(route.coords)), "Expected west-east walk")
    require(all(route.distance(dot) < .01 for _, dot in stops), "Route misses a stop")
    for (name, first), (_, second) in pairwise(stops):
        leg = substring(route, route.project(first), route.project(second))
        require(leg.length >= 60, "Short walking leg")
        yield name, line_interpolate_point(leg, [i / 100 for i in range(101)], normalized=True)


def _proximity(samples, lines):
    nearby = [distance(samples, line) <= 11 for line in lines]
    return [sum(column) >= 2 for column in zip(*nearby, strict=True)]


def _sustained(nearby):
    return any(yes and len(list(run)) >= 40 for yes, run in groupby(nearby))


class Plate(NamedTuple):
    names: list
    legs: dict
    groups: dict

    def findings(self):
        hits = []
        for kind, lines in self.groups.items():
            for name, samples in self.legs.items():
                nearby = _proximity(samples, lines)
                if _sustained(nearby):
                    hits.append((name, kind))
                else:
                    require(sum(nearby) <= 20, "Indeterminate competition")
        require(len(hits) <= 1, "Multiple competing legs or layers")
        return hits


def _read(pdf):
    try:
        doc = pdfplumber.open(BytesIO(pdf))
    except PdfminerException as error:
        raise ValueError("Unreadable competition plate") from error
    with doc:
        require(len(doc.pages) == 1, "Expected a single page")
        page = doc.pages[0]
        stops, masks = _stops(page)
        route, = _paths(page, "route")
        groups = {kind: _paths(page, kind) for kind in KINDS}
        _check_backdrop(page, masks, route, groups)
        return Plate([name for name, _ in stops], dict(_legs(stops, route)), groups)


def names(pdf: bytes) -> list[str]:
    """Return the names in order of the west-to-east stops."""
    return _read(pdf).names


def detect(pdf: bytes) -> list[tuple[str, str]]:
    return _read(pdf).findings()


def _movement(original, altered, samples):
    moved = [(a, b) for a, b in zip(original, altered, strict=True) if a != b]
    require(len(moved) == 2, "Exactly two lines must move")
    west, east = samples[0].x, samples[-1].x
    require(all(west < a[0] < east and west < b[0] < east for old, new in moved
                for a, b in zip(old.coords, new.coords, strict=True) if a != b),
            "Line moved outside the target leg")
    return moved


def _position(values):
    x, y = values
    return float(x), 449 - float(y)


def _replay(clean, altered, moved):
    """Replay just the two measured path movements against the original resources."""
    writer = PdfWriter(clone_from=BytesIO(clean))
    page = writer.pages[0]
    content = page.get_contents()
    ops = content.operations
    new_ops = PdfReader(BytesIO(altered)).pages[0].get_contents().operations
    expected = Counter((a, b) for old, new in moved for a, b in zip(old.coords, new.coords, strict=True) if a != b)
    actual = Counter()
    for index, (old, new) in enumerate(zip(ops, new_ops, strict=True)):
        if old == new:
            continue
        require(old[1] == new[1] and old[1] in (b"m", b"l"), "Unexpected change outside path coordinates")
        actual[_position(old[0]), _position(new[0])] += 1
        ops[index] = new
    require(actual == expected, "Movement outside the competing lines")
    content.operations = ops
    page.replace_contents(content)
    result = BytesIO()
    writer.write(result)
    return raster(result.getvalue(), 0, DPI)


def _visible(image, point, role):
    color = tuple(round(channel * 255) for channel in PALETTE[role])
    return dist(image.getpixel((int(point.x * 2), int(point.y * 2))), color) < 35


def _legend(before, after):
    strip = (0, 786, 1240, 898)
    require(before.crop(strip) == after.crop(strip), "Changed legend")
    for role, x in (("route", 42), ("road", 165), ("stream", 245), ("water", 333)):
        require(_visible(after, Point(x, 414), role), "Invisible legend swatch")


def _visible_competition(samples, lines, image, kind):
    nearby = _proximity(samples, lines)
    require(_sustained(nearby), "Both moved lines must flank the same leg")
    visible = 0
    for point, close in zip(samples, nearby, strict=True):
        if not close:
            continue
        a, b = (line.interpolate(line.project(point)) for line in lines)
        if (a.distance(b) >= 2 and _visible(image, point, "route")
                and _visible(image, a, kind) and _visible(image, b, kind)):
            visible += 1
    require(visible >= .7 * sum(nearby), "Competition missing in rendered ink")


def verify(clean: bytes, altered: bytes, kind: str) -> str:
    """Return the western endpoint of the only crowded leg, or refuse the pair."""
    require(kind in KINDS, "Unknown competition class")
    old, new = _read(clean), _read(altered)
    require(not old.findings() and old.names == new.names, "Contaminated or mismatched control")
    hits = new.findings()
    require(len(hits) == 1 and hits[0][1] == kind, "Wrong or missing competition")
    name = hits[0][0]
    moved = _movement(old.groups[kind], new.groups[kind], new.legs[name])
    before, after = (raster(pdf, 0, DPI) for pdf in (clean, altered))
    require(before.size == after.size == (1240, 898), "Unexpected sheet dimensions")
    _legend(before, after)
    expected = _replay(clean, altered, moved)
    require(ImageChops.difference(expected, after).getbbox() is None, "Unexpected pixels outside path movement")
    _visible_competition(new.legs[name], [line for _, line in moved], after, kind)
    return name
