"""A6. Read the synthetic review plates independently, without seeds or renderer state."""
from io import BytesIO
from itertools import combinations
from math import ceil, dist, floor, isclose

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from PIL import ImageChops
from pypdf import PdfReader
from shapely import LineString, Point, Polygon, box, union_all

from ..pdf_support import raster
from .atlas import require


FRAME = box(30, 78, 590, 388)
DPI = 144
PIXELS_PER_PT = DPI / 72
WIDTHS = {"stream": 1.1, "road": 1.5, "route": 2.5}
COLORS = {"stream": (.12, .46, .68), "road": (.54, .39, .28), "route": (.75, .17, .13),
          "water": (.65, .83, .9)}


def _box(mark):
    return box(mark["x0"], mark["top"], mark["x1"], mark["bottom"])


def _label_name(rect, words):
    mask = _box(rect)
    require(FRAME.contains_properly(mask), "Stop label outside map frame")
    inside = [w for w in words if mask.intersects(_box(w))]
    require(len(inside) == 1 and mask.covers(_box(inside[0])), "Expected one name per label")
    word = inside[0]
    size = word["size"]
    require((isclose(size, 11) or isclose(size, 14))
            and abs(rect["width"] - word["width"] - 4) < .05
            and abs(rect["height"] - (16*size/11 - 2)) < .05, "Invalid stop label")
    return word["text"], mask


def _labels(page):
    require((page.width, page.height) == (620, 449)
            and any(r["stroke"] and _box(r).equals(FRAME) for r in page.rects), "Wrong map frame")
    words = page.extract_words(keep_blank_chars=True, use_text_flow=True, x_tolerance=.25,
                               y_tolerance=.25, extra_attrs=["fontname", "size"])
    mapped = [w for w in words if FRAME.intersects(_box(w))]
    masks = {}
    for rect in page.rects:
        if rect["fill"] and rect["non_stroking_color"] == (1, 1, 1):
            name, mask = _label_name(rect, mapped)
            require(name.strip() and name not in masks, "Missing or duplicate name")
            masks[name] = mask
    require(len(masks) == len(mapped), "Unexpected text inside map frame")
    require(len(masks) >= 4 and all(a.disjoint(b) for a, b in combinations(masks.values(), 2)),
            "Missing or overlapping labels")
    return masks


def _anchors(page, masks):
    dots = [Point(c["x0"] + 4, c["top"] + 4) for c in page.curves
            if c["fill"] and isclose(c["width"], 8, abs_tol=.01) and isclose(c["height"], 8, abs_tol=.01)]
    require(len(dots) == len(masks), "Stop count mismatch")
    anchors = {}
    for name, mask in masks.items():
        require(all(dot.distance(mask) > 4 for dot in dots), "Covered stop")
        ranked = sorted(dots, key=mask.centroid.distance)
        require(mask.centroid.distance(ranked[0]) < mask.centroid.distance(ranked[1]), "Ambiguous stop")
        anchors[name] = ranked[0]
    require(len(set(anchors.values())) == len(masks), "Shared stop")
    return anchors


def _lines(paths, kind):
    """Check both encodings so changed ink cannot hide a contact."""
    strokes = []
    for path in paths:
        if not path["stroke"]:
            continue
        match_width = path["linewidth"] == WIDTHS[kind]
        match_color = path["stroking_color"] == COLORS[kind]
        if match_width or match_color:
            line = LineString(path["pts"])
            if line.intersects(FRAME):  # Exclude legend swatches.
                require(match_width and match_color, "Unexpected network stroke")
                strokes.append(line)
    return union_all(strokes)


def _read(pdf):
    try:
        doc = pdfplumber.open(BytesIO(pdf))
    except PdfminerException as error:
        raise ValueError("Unreadable synthetic plate") from error
    with doc:
        require(len(doc.pages) == 1, "Expected one synthetic plate")
        page = doc.pages[0]
        masks = _labels(page)
        anchors = _anchors(page, masks)
        paths = page.curves + page.lines
        layers = {kind: _lines(paths, kind) for kind in WIDTHS}
        layers["water"] = union_all([Polygon(c["pts"]) for c in page.curves
                                     if c["fill"] and c["non_stroking_color"] == COLORS["water"]])
        require(all(not g.is_empty and g.is_valid for g in layers.values()), "Missing or invalid geography")
        return masks, anchors, layers


def names(pdf: bytes) -> list[str]:
    """List every stop in neutral order, without classification or pair information."""
    return sorted(_read(pdf)[0])


def detect(pdf: bytes) -> list[tuple[str, str]]:
    """Single-sheet automatic comparison. Include even slight touches by the painted stroke."""
    masks, _, layers = _read(pdf)
    return [(name, kind) for name, mask in masks.items() for kind, geom in layers.items()
            if mask.distance(geom) <= WIDTHS.get(kind, 0) / 2]


def _translation(clean, altered):
    """The two plates may differ only by translation of one mask and its text."""
    pages = [PdfReader(BytesIO(raw)).pages[0] for raw in (clean, altered)]
    require(pages[0].mediabox == pages[1].mediabox, "Sheet size changed")
    ops = [page.get_contents().operations for page in pages]
    changes = [(a, b) for a, b in zip(*ops, strict=True) if a != b]
    require(len(changes) == 2, "Expected just one moved background and one moved name")
    (mask, old_op), (new_mask, new_op) = changes[0]
    (text, old_text_op), (new_text, new_text_op) = changes[1]
    require(old_op == new_op == b"re" and old_text_op == new_text_op == b"Tm"
            and mask[2:] == new_mask[2:] and text[:4] == new_text[:4], "Only label coordinates may change")
    motion = (mask[0]-new_mask[0], mask[1]-new_mask[1])
    require(dist(motion, (text[4]-new_text[4], text[5]-new_text[5])) < .01, "Expected a rigid label move")


def _matches(pixel, rgb):
    """Allow antialiasing within 16 RGB units of the feature ink."""
    return dist(pixel, rgb) <= 16


def _pixels(mask):
    return tuple(v * PIXELS_PER_PT for v in mask.bounds)


def _check_raster(clean, altered, old_mask, mask, kind, hidden):
    before, after = (raster(raw, 0, DPI) for raw in (clean, altered))
    require(before.size == after.size, "Raster size changed")
    delta = ImageChops.difference(before, after)
    for region in (old_mask, mask):
        left, top, right, bottom = _pixels(region)
        # Allow a single antialiased edge pixel outside each painted rectangle.
        delta.paste(0, (floor(left)-1, floor(top)-1, ceil(right)+1, ceil(bottom)+1))
    require(delta.getbbox() is None, "Unexpected changes outside moved label")

    # Confirm the feature really disappeared in the final drawing. Geometry alone
    # could count a stream already hidden under a different feature or drawn on top.
    rgb = tuple(round(v * 255) for v in COLORS[kind])
    clip = tuple(round(value) for value in _pixels(mask))
    original = before.crop(clip).get_flattened_data()
    revised = after.crop(clip).get_flattened_data()
    lost = sum(_matches(p, rgb) and not _matches(q, rgb) for p, q in zip(original, revised, strict=True))
    # Thin strokes have a higher share of antialiased edge pixels than fills.
    area = hidden.area if kind == "water" else hidden.length * WIDTHS[kind]
    fraction = 2/3 if kind == "water" else 1/3
    require(lost >= max(8, fraction * area * PIXELS_PER_PT**2), "No substantial visible loss of feature ink")


def verify(clean: bytes, altered: bytes, kind: str) -> str:
    """Derive the one moved stop from paired drawings, then check the claimed class."""
    require(kind in ("stream", "road", "water"), "Unknown defect class")
    original, anchors, layers = _read(clean)
    changed, revised, _ = _read(altered)
    require(anchors == revised, "Stop identities or associations changed")
    _translation(clean, altered)
    moved = [name for name, mask in changed.items() if mask != original[name]]
    require(len(moved) == 1, "Only one label may move")
    name = moved[0]
    for role, layer in layers.items():
        limit = WIDTHS.get(role, 0) / 2
        require(all(mask.distance(layer) > limit for mask in original.values()), "Contaminated control")
        if role != kind:
            require(changed[name].distance(layer) > limit, "More than one defect")
    hidden = layers[kind].intersection(changed[name])
    require(hidden.area >= 40 if kind == "water" else hidden.length >= 6, "Insufficient coverage")
    _check_raster(clean, altered, original[name], changed[name], kind, hidden)
    return name
