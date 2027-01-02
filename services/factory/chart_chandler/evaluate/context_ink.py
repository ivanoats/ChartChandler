"""A6. Check fixed name and symbol geometry while one geographic patch grows."""
from io import BytesIO
from math import isclose
from typing import NamedTuple

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from PIL import ImageChops, ImageDraw
from pypdf import PdfReader, PdfWriter
from shapely import Point, Polygon, box
from shapely.affinity import scale

from ..pdf_support import raster
from .atlas import require
from .holdout_ink import DPI, _box, _matches, _pixels


PAGE = (0, 0, 460, 330)
FRAME = box(26, 66, 434, 266)
WHITE, INK = (255, 255, 255), (36, 55, 68)
GUIDES = {
    "island": ("Island waters", "Beacon", (246, 240, 217), (108, 147, 141)),
    "woodland": ("Woodland hills", "Lookout", (197, 219, 189), (101, 135, 102)),
}
SIDES = ("left", "right")


class Layout(NamedTuple):
    name: str
    mask: Polygon
    glyphs: tuple
    dots: tuple[Point, Point]

    @property
    def closest(self):
        distances = [self.mask.centroid.distance(point) for point in self.dots]
        require(abs(distances[0] - distances[1]) > .01, "Tied point distances")
        return distances.index(min(distances))


def _rgb(color):
    require(isinstance(color, (tuple, list)) and len(color) == 3, "Expected RGB ink")
    return tuple(round(channel * 255) for channel in color)


def _layout(page):
    require(page.mediabox == page.cropbox == page.bleedbox == PAGE
            and page.trimbox == (9, 9, 451, 321) and not page.rotation
            and "Annots" not in page.page_obj.attrs, "Unexpected page geometry or annotations")
    circles = [curve for curve in page.curves if isclose(curve["width"], 8) and isclose(curve["height"], 8)]
    require(len(circles) == 3 and all(c["stroke"] and c["fill"] and c["linewidth"] == 2
            and _rgb(c["stroking_color"]) == INK and _rgb(c["non_stroking_color"]) == WHITE
            and sum(op == "c" for op, *_ in c["path"]) == 4 for c in circles), "Expected three identical dots")
    dots = sorted((_box(c).centroid for c in circles), key=lambda p: p.x)
    key = dots.pop(0)
    require(key == Point(31, 294) and dots[0].y == dots[1].y and dots[1].x - dots[0].x == 62
            and all(FRAME.covers(p.buffer(5)) for p in dots), "Incorrect point separation or legend dot")
    words = page.extract_words(use_text_flow=True, return_chars=True, extra_attrs=["size", "non_stroking_color"])
    labels = [w for w in words if FRAME.intersects(_box(w))]
    masks = [_box(r) for r in page.rects if r["fill"] and r["non_stroking_color"] == (1, 1, 1)
             and FRAME.covers(_box(r))]
    require(len(labels) == len(masks) == 1, "Expected one printed place name")
    label, mask = labels[0], masks[0]
    require(isclose(label["size"], 12) and _rgb(label["non_stroking_color"]) == INK
            and mask.hausdorff_distance(_box(label).buffer(2, join_style="mitre")) < .5,
            "Wrong label size, color or padding")
    return Layout(label["text"], mask, tuple(_box(c) for c in label["chars"]), tuple(dots))


def _patches(page, layout, family):
    title, symbol, fill, stroke = GUIDES[family]
    require(page.crop((0, 0, 460, 66)).extract_text() == title
            and page.crop((0, 266, 460, 330)).extract_text() == symbol + " Fictional guide / Not to scale",
            "Unexpected title or legend")
    marks = [c for c in page.curves if c["fill"] and _rgb(c["non_stroking_color"]) == fill]
    require(len(marks) == 2 and all(mark["stroke"] and _rgb(mark["stroking_color"]) == stroke
            and mark["linewidth"] == .8 and all(op in ("m", "l", "h") for op, *_ in mark["path"])
            for mark in marks), "Wrong grouping patch count or style")
    patches = [Polygon(mark["pts"]) for mark in marks]
    require(all(p.is_valid and FRAME.covers(p) for p in patches)
            and patches[0].distance(patches[1]) >= 3, "Invalid or insufficiently separated patches")
    patches.sort(key=lambda p: p.distance(layout.dots[0]))
    require(all(p.covers(dot.buffer(6)) for p, dot in zip(patches, layout.dots, strict=True)),
            "Expected one point in each patch")
    return patches


def _read(pdf, family=None):
    try:
        doc = pdfplumber.open(BytesIO(pdf))
    except PdfminerException as error:
        raise ValueError("Unreadable context plate") from error
    with doc:
        require(len(doc.pages) == 1, "Expected one page")
        page = doc.pages[0]
        layout = _layout(page)
        return layout, _patches(page, layout, family) if family else None


def nearest(pdf: bytes) -> str:
    """Single-sheet distance rule without knowledge of family, assignment or grouping."""
    return SIDES[_read(pdf)[0].closest]


def _visible(pdf, layout):
    image = raster(pdf, 0, DPI)
    require(image.size == (920, 660), "Wrong image dimensions")
    for point in (*layout.dots, Point(31, 294)):
        x, y = round(point.x * 2), round(point.y * 2)
        require(_matches(image.getpixel((x, y)), WHITE) and all(
            _matches(image.getpixel(p), INK) for p in ((x-8, y), (x+8, y), (x, y-8), (x, y+8))
        ), "Missing point ink")
    background = image.crop(tuple(round(v) for v in _pixels(layout.mask))).get_flattened_data()
    require(sum(_matches(pixel, WHITE) for pixel in background) > len(background) / 2, "Missing name background")
    for glyph in layout.glyphs:
        pixels = image.crop(tuple(round(v) for v in _pixels(glyph))).get_flattened_data()
        require(sum(_matches(pixel, INK) for pixel in pixels) >= 12, "Missing visible lettering")
    return image


def _check_foreground(before, after, layout):
    delta = ImageChops.difference(before, after)
    boxes = [(0, 0, 920, 132), (0, 532, 920, 660)]
    # Ignore subpixel antialiasing at the very edge of the white background.
    boxes.append(tuple(round(v) for v in _pixels(layout.mask.buffer(-.5))))
    for dot in layout.dots:
        x, y = round(2 * dot.x), round(2 * dot.y)
        boxes.append((x - 10, y - 10, x + 10, y + 10))
    require(all(delta.crop(bounds).getbbox() is None for bounds in boxes), "Changed foreground pixels")


def _mirror(left, right, layout):
    axis = layout.dots[0].x + 31
    reflected = scale(left, xfact=-1, origin=(axis, 0))
    require(reflected.symmetric_difference(right).area < .05, "Unequal mirrored patches")


def _replay(neutral, variant, old, new):
    """Render just the measured polygon substitution against neutral resources."""
    writer = PdfWriter(clone_from=BytesIO(neutral))
    page = writer.pages[0]
    content = page.get_contents()
    operations = content.operations
    after = PdfReader(BytesIO(variant)).pages[0].get_contents().operations
    require(len(operations) == len(after), "Extra or missing drawing operations")
    expected = [(a, b) for a, b in zip(old.exterior.coords[:-1], new.exterior.coords[:-1], strict=True) if a != b]
    actual = []
    for i, (a, b) in enumerate(zip(operations, after, strict=True)):
        if a != b:
            require(a[1] == b[1] and a[1] in (b"m", b"l"), "Unexpected drawing change")
            actual.append(tuple((float(offset[0]), 330-float(offset[1])) for offset, _ in (a, b)))
            operations[i] = b
    require(actual == expected, "Changed marks outside grouping patch")
    content.operations = operations
    page.replace_contents(content)
    result = BytesIO()
    writer.write(result)
    return raster(result.getvalue(), 0, DPI)


def _connections(image, layout, fill):
    """Flood the printed fill next to each point, testing for a path to the name."""
    name = layout.mask.centroid
    connected = set()
    for i, point in enumerate(layout.dots):
        copy = image.copy()
        start = (round(point.x * 2), round(point.y * 2) + (13 if name.y > point.y else -13))
        require(_matches(copy.getpixel(start), fill), "Missing patch at point")
        token = (255, 0, 255)
        ImageDraw.floodfill(copy, start, token, thresh=8)
        near = copy.crop(tuple(round(v) for v in _pixels(layout.mask.buffer(2))))
        if token in near.get_flattened_data():
            connected.add(i)
    return connected


def grouped(pdf: bytes, family: str) -> str:
    """Choose a point solely by a visible fill path on this page, abstaining for zero or two paths."""
    require(family in GUIDES, "Unknown context family")
    layout, _ = _read(pdf, family)
    connected = _connections(_visible(pdf, layout), layout, GUIDES[family][2])
    return SIDES[connected.pop()] if len(connected) == 1 else "unsure"


def _check_extension(base, patch, mask):
    require(patch.covers(mask) and base.difference(patch).area < .05,
            "Patch must extend behind the whole name")
    # Limit both total additional ink and long, narrow excursions away from the name.
    growth = patch.difference(base)
    require(1500 <= growth.area <= 2200, "Unexpected patch growth area")
    require(mask.centroid.buffer(54).covers(growth), "Patch growth too far from name")


def verify(pages: dict[str, bytes], family: str, target: str, control: bool, *, below: bool | None = None) -> str:
    """Measure neutral and both counterfactuals before exposing any image."""
    expected = {"neutral"} if control else {"neutral", "supporting", "opposing"}
    require(family in GUIDES and target in SIDES and type(control) is bool and pages.keys() == expected,
            "Incorrect context set")
    layout, base = _read(pages["neutral"], family)
    chosen = SIDES.index(target)
    center, point = layout.mask.centroid, layout.dots[chosen]
    toward_rival = 1 if target == "left" else -1
    offset = 0 if control else toward_rival * 28.5
    require(layout.closest == chosen and isclose(center.x - point.x, offset, abs_tol=.001)
            and isclose(abs(center.y - point.y), 23, abs_tol=.001) and (below is None or below == (center.y > point.y)),
            "Unexpected name offset")
    _mirror(*base, layout)
    require(all(shape.distance(layout.mask) > 1 for shape in base), "Name touches neutral patch")
    fill = GUIDES[family][2]
    original = _visible(pages["neutral"], layout)
    require(not _connections(original, layout, fill), "Unexpected visible grouping")
    if control:
        return layout.name

    extended = list(base)
    for treatment, i in (("supporting", chosen), ("opposing", 1-chosen)):
        pdf = pages[treatment]
        other, patches = _read(pdf, family)
        require(other == layout and patches[1-i] == base[1-i], "Point, name or opposite patch changed")
        patch = patches[i]
        _check_extension(base[i], patch, layout.mask)
        image = _visible(pdf, layout)
        _check_foreground(original, image, layout)
        require(ImageChops.difference(_replay(pages["neutral"], pdf, base[i], patch), image).getbbox() is None,
                "Unexpected pixels outside patch substitution")
        require(_connections(image, layout, fill) == {i}, "Unexpected visible grouping")
        extended[i] = patch
    _mirror(*extended, layout)
    return layout.name
