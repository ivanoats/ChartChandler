"""A6. Measure local name placement and ink in the delivered print plates."""
from io import BytesIO
from itertools import combinations
from math import ceil, floor, isclose
from typing import NamedTuple

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from PIL import ImageChops
from pypdf import PdfReader
from shapely import LineString, Point, Polygon, box

from ..pdf_support import raster
from .atlas import require
from .holdout_ink import DPI, _box, _matches, _pixels, _translation


TITLES = {"City line": "transit", "Island ferries": "ferry", "Ridge trail": "hike"}
ROUTES = {"transit": ((174, 36, 85), 5), "ferry": ((20, 85, 133), 2.6), "hike": ((167, 66, 28), 2.4)}
PAGE = (0, 0, 620, 440)
DARK, SECONDARY, MUTED = (36, 55, 68), (66, 86, 96), (134, 149, 151)
WHITE = (255, 255, 255)
FRAME = box(0, 66, 620, 378)


class Name(NamedTuple):
    mask: Polygon
    anchor: Point
    color: tuple
    glyphs: tuple
    kind: str | None


class Plate(NamedTuple):
    family: str
    labels: dict[str, Name]

    def findings(self):
        return [(name, label.kind) for name, label in self.labels.items() if label.kind]


def _rgb(color):
    require(isinstance(color, (list, tuple)) and len(color) == 3, "Expected RGB ink")
    return tuple(round(v * 255) for v in color)


def _anchors(page):
    markers = [c for c in page.curves if 66 < c["top"] < 378 and
               isclose(c["width"], 8, abs_tol=.01) and isclose(c["height"], 8, abs_tol=.01)]
    require(all(c["stroke"] and c["fill"] and c["linewidth"] == 2 and
                _rgb(c["stroking_color"]) == DARK and _rgb(c["non_stroking_color"]) == WHITE
                for c in markers), "Wrong point style")
    require(all(FRAME.contains(_box(c).buffer(1)) for c in markers), "Clipped point")
    dots = [_box(c).centroid for c in markers]
    require(len(dots) == len(set(dots)) == 6, "Expected six distinct points")
    return dots


def _name(word, mask, dots):
    bounds = _box(word)
    require(bounds.buffer(2, join_style="mitre").hausdorff_distance(mask) < .5,
            "Unexpected label padding")
    ink = _rgb(word["non_stroking_color"])
    require(ink in (DARK, SECONDARY, MUTED), "Unexpected label color")
    ranked = sorted(dots, key=bounds.distance)
    glyphs = tuple(_box(char) for char in word["chars"])
    point = ranked[0]
    require(bounds.centroid.distance(point) < min(bounds.centroid.distance(p) for p in ranked[1:]),
            "Name center and edge disagree")
    near, second, third = [bounds.distance(p) for p in ranked[:3]]
    require(mask.distance(point) > 5 and third - near > 16, "Covered point or multiple rivals")
    if 16 <= near <= 28 and 1 <= second - near <= 5:
        require(ink != MUTED, "Combined contrast and placement change")
        return Name(mask, point, ink, glyphs, "association")
    require(8 <= near <= 15 and second - near > 16, "Indeterminate association")
    return Name(mask, point, ink, glyphs, "contrast" if ink == MUTED else None)


def _labels(page):
    dots = _anchors(page)
    words = page.extract_words(use_text_flow=True, return_chars=True, extra_attrs=["size", "non_stroking_color"])
    name_words = [word for word in words if isclose(word["size"], 12) and FRAME.covers(_box(word))]
    masks = [_box(r) for r in page.rects if r["fill"] and r["non_stroking_color"] == (1, 1, 1)
             and FRAME.covers(_box(r))]
    require(len(name_words) == len(masks) == 6 and all(a.disjoint(b) for a, b in combinations(masks, 2)),
            "Expected six separate name plates")
    labels = {}
    for word in name_words:
        matches = [mask for mask in masks if mask.covers(_box(word))]
        require(len(matches) == 1, "Missing name background")
        labels[word["text"]] = _name(word, matches[0], dots)
    require(len({label.anchor for label in labels.values()}) == 6, "Repeated name or point")
    return labels


def _route_strokes(page, family_name):
    color, width = ROUTES[family_name]
    styles = ((WHITE, width + 2), (color, width))
    for mark in page.curves + page.lines + page.rects:
        if not mark["stroke"] or not FRAME.intersects(_box(mark)):
            continue
        ink, weight = _rgb(mark["stroking_color"]), mark["linewidth"]
        if ink != color and weight not in (width, width + 2):
            continue
        require((ink, weight) in styles and not mark["dash"] and not mark["fill"]
                and all(op in ("m", "l") for op, *_ in mark["path"]), "Unexpected route style")
        yield LineString(mark["pts"]), weight


def _clear_route(page, plate):
    """Require the ink and wider white casing to clear every point name."""
    strokes = []
    for path, weight in _route_strokes(page, plate.family):
        require(all(path.distance(label.mask) > weight / 2 + .001 for label in plate.labels.values()),
                "Route or casing touches a label")
        strokes.append((path, weight))
    width = ROUTES[plate.family][1]
    require([w for _, w in strokes] == [width + 2, width] and strokes[0][0] == strokes[1][0],
            "Expected one cased route")
    course = strokes[0][0]
    require(all(course.distance(label.anchor) < .01 for label in plate.labels.values()),
            "Route misses a point")


def _read(pdf):
    try:
        doc = pdfplumber.open(BytesIO(pdf))
    except PdfminerException as error:
        raise ValueError("Unreadable judgment plate") from error
    with doc:
        require(len(doc.pages) == 1, "Expected one map")
        page = doc.pages[0]
        require(page.mediabox == page.cropbox == page.bleedbox == PAGE
                and page.trimbox == (9, 9, 611, 431) and not page.rotation, "Unexpected page geometry")
        require("Annots" not in page.page_obj.attrs, "Unexpected page annotations")
        title = "".join(c["text"] for c in page.chars if isclose(c["size"], 23) and c["top"] < 66)
        require(title in TITLES, "Unrecognized family")
        plate = Plate(TITLES[title], _labels(page))
        _clear_route(page, plate)
        require(len(plate.findings()) <= 1, "Multiple defects")
        return plate


def family(pdf: bytes) -> str:
    return _read(pdf).family


def side(pdf: bytes) -> str:
    plate = _read(pdf)
    findings = plate.findings()
    require(len(findings) == 1, "No altered name")
    return "left" if plate.labels[findings[0][0]].anchor.x < 310 else "right"


def names(pdf: bytes) -> list[str]:
    return sorted(_read(pdf).labels)


def detect(pdf: bytes) -> list[tuple[str, str]]:
    """Single-sheet vector reference, without the seed, key or companion image."""
    return _read(pdf).findings()


def _ink_change(clean, altered):
    ops = [PdfReader(BytesIO(pdf)).pages[0].get_contents().operations for pdf in (clean, altered)]
    changes = [(a, b) for a, b in zip(*ops, strict=True) if a != b]
    require(len(changes) == 1, "Expected one ink change")
    old, new = changes[0]
    require(old[1] == new[1] == b"rg" and _rgb(old[0]) in (DARK, SECONDARY) and _rgb(new[0]) == MUTED,
            "Only the name ink may change")


def _clip(mask):
    left, top, right, bottom = _pixels(mask)
    return floor(left) - 1, floor(top) - 1, ceil(right) + 1, ceil(bottom) + 1


def _visible(pdf, plate):
    image = raster(pdf, 0, DPI)
    require(image.size == (1240, 880), "Unexpected raster dimensions")
    for label in plate.labels.values():
        x, y = round(label.anchor.x * 2), round(label.anchor.y * 2)
        require(_matches(image.getpixel((x, y)), WHITE) and all(
            _matches(image.getpixel(p), DARK) for p in ((x-8, y), (x+8, y), (x, y-8), (x, y+8))
        ), "Hidden point marker")
        pixels = image.crop(_clip(label.mask)).get_flattened_data()
        require(sum(_matches(pixel, WHITE) for pixel in pixels) > len(pixels) / 2,
                "Missing visible background")
        for glyph in label.glyphs:
            samples = image.crop(tuple(round(v) for v in _pixels(glyph))).get_flattened_data()
            require(sum(_matches(v, label.color) for v in samples) >= 12, "Missing visible lettering")
    return image


def verify(clean: bytes, altered: bytes, kind: str) -> str:
    """Require a single visible change with the original point still nearest."""
    old, new = _read(clean), _read(altered)
    require(not old.findings() and old.family == new.family and old.labels.keys() == new.labels.keys(),
            "Contaminated or mismatched control")
    findings = new.findings()
    require(len(findings) == 1 and findings[0][1] == kind, "Wrong or missing change")
    name = findings[0][0]
    a, b = old.labels[name], new.labels[name]
    require(a.anchor == b.anchor, "Name switched points")
    try:
        check = _translation if kind == "association" else _ink_change
        check(clean, altered)
    except (IndexError, TypeError, ValueError) as error:
        raise ValueError(f"Unexpected PDF drawing operations: {error}") from error
    before, after = _visible(clean, old), _visible(altered, new)
    delta = ImageChops.difference(before, after)
    for label, shown, other in ((a, before, after), (b, after, before)):
        clip = _clip(label.mask)
        p, q = (img.crop(clip).get_flattened_data() for img in (shown, other))
        changed = sum(_matches(i, label.color) and not _matches(j, label.color)
                      for i, j in zip(p, q, strict=True))
        require(changed > 10 * len(name), "Invisible change")
        delta.paste(0, clip)
    require(delta.getbbox() is None, "Unexpected pixel change outside name")
    return name
