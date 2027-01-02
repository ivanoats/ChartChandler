"""A6 physical controls for the two independently drawn page families.

All dimensions in points from the upper left of the physical page, except
trail_x which is measured from the inner edge of the alternating margin.
"""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
import math
import re

from .atlas import require
from .pdf import Rect


@dataclass(frozen=True)
class Placement:
    name: str | None
    top: int
    title: int
    bar: int
    trail_x: int
    trail_y: int
    wood: float


def placement(name, width, height):
    if name == "folio":
        return Placement(name, 56, height+92, height+123, width-144, height+76, height+124)
    if name == "frieze":
        return Placement(name, 128, 58, 82, 0, 110, 109.5)
    require(name is None, "Unknown composition")
    return Placement(None, 92, 77, height+113, 0, height+135, height+134.5)


def _paint(mark, role, palette, *, weight=None, dash=()):
    channel = "fill" if weight is None else "stroke"
    color = mark["fill" if channel == "fill" else "color"]
    rgb = [c/255 for c in bytes.fromhex(palette[role][1:])]
    return (color and math.dist(color, rgb) < .001 and mark[channel+"_opacity"] == 1
            and (weight is None or (abs(mark["width"]-weight) < .01
                                    and tuple((mark["dash"] or ([], 0))[0]) == dash)))


def check_backing(drawings, index, edition, composition, palette):
    """Press clearance requires a complete, measurable rectangle for each fill."""
    mark = drawings[index]
    enclosed = edition == "transit"
    require(len(mark["items"]) == 1 and not mark.get("compound_fill")
            and abs(mark["fill_opacity"] - (1 if enclosed else .86)) < .001
            and (_paint(mark, "ink", palette, weight=.45) if enclosed else not mark["stroke_opacity"]),
            "Changed press label background")
    if composition == "frieze" and not enclosed:
        rect = mark["rect"]
        underline = drawings[index+1] if index+1 < len(drawings) else None
        require(underline and len(underline["items"]) == 1 and underline["items"][0][0] == "l"
                and math.dist(underline["rect"], (rect.x0, rect.y1, rect.x1, rect.y1)) < .01
                and _paint(underline, "ink", palette, weight=.45), "Missing press label underline")


def _casing(marks, palette, role, weight, case_role, case_weight):
    """Every corresponding ink path, including the key, needs its own shared casing."""
    total = 0
    for index, mark in enumerate(marks):
        if mark["items"][0][0] != "l" or not _paint(mark, role, palette, weight=weight):
            continue
        require(index and marks[index-1]["items"] == mark["items"]
                and _paint(marks[index-1], case_role, palette, weight=case_weight),
                f"Missing or incorrect {role} casing")
        total += 1
    require(total == sum(1 for d in marks if d["items"][0][0] == "l"
                         and _paint(d, case_role, palette, weight=case_weight)),
            f"Unpaired {role} casing")


def _shores(marks, palette, frame):
    """Require one cased line per actual water edge, excluding artificial clips."""
    _casing(marks, palette, "stream", .8, "paper", 2.8)
    expected, observed = Counter(), Counter()
    for mark in marks:
        items = mark["items"]
        if items[0][0] != "l":
            continue
        if _paint(mark, "water", palette):
            vertices = [items[0][1], *(item[2] for item in items)]
            for a, b in zip(vertices, vertices[1:] + vertices[:1], strict=True):
                if a == b or any(max(abs(a[i%2]-v), abs(b[i%2]-v)) < .001 for i, v in enumerate(frame)):
                    continue
                expected[tuple(sorted((a, b)))] += 1
        if _paint(mark, "stream", palette, weight=.8):
            for _, a, b in items:
                observed[tuple(sorted((a, b)))] += 1
    require(expected == observed, "Incorrect shoreline edges or artificial line at frame clip")


def _rulers(marks, palette, frame, bar_y):
    """Both rulers are centred strips of whole scale-bar lengths."""
    bars = [m["rect"].width for m in marks if abs(m["rect"].y0-bar_y) < .1
            and m["rect"].height == 0 and _paint(m, "ink", palette, weight=2)]
    require(len(bars) == 1 and 0 < bars[0] <= frame.width, "Missing or ambiguous reference bar")
    unit, = bars
    count = int(frame.width / unit)
    if count % 2 == 0:
        count -= 1
    start = frame.x0 + (frame.width-count*unit)/2
    for y in (frame.y0-4, frame.y1+2):
        cells = [m for m in marks if m["items"][0][0] == "re" and abs(m["rect"].y0-y) < .05]
        require(len(cells) == count, "Wrong number of ruler segments")
        for i, cell in enumerate(sorted(cells, key=lambda c: c["rect"].x0)):
            expected = (start+i*unit, y, start+(i+1)*unit, y+2)
            require(math.dist(cell["rect"], expected) < .01 and _paint(cell, "ink", palette, weight=.45)
                    and (not cell["fill"] if i%2 else _paint(cell, "ink", palette)), "Incorrect distance ruler")


def endpoints(texts, start, finish):
    pairs = [text for text in texts if " to " in text]
    require(start != finish and pairs == [f"{start} to {finish}"], "Wrong or ambiguous overview endpoints")


def _legend(margins, drawings, position, left, palette, symbols=None):
    """Identify samples by both the corresponding label and the painted symbol."""
    folio = position.name == "folio"
    labels = ["Trail", "Stop", "Road", "Stream", "Contour", "Water", "Woodland"]
    weights = {"Trail": 2.5, "Road": 1.5, "Stream": 1.1, "Contour": .4}
    for i, text in enumerate(labels):
        spans = [s for s in margins if s["text"] == text]
        require(len(spans) == 1, f"Missing or repeated {text} key")
        x, y = spans[0]["origin"]
        x -= 17 if folio else 16
        y -= 3
        if folio:
            expected_x = left + position.trail_x + (72 if i%2 or text == "Woodland" else 0)
            require(abs(x-expected_x) < .05 and abs(y-position.trail_y-(i//2)*16) < .05,
                    f"Misplaced {text} column key")
        else:
            require(abs(y-position.trail_y) < .05, f"Misplaced {text} strip key")
        if text in weights:
            expected = (x, y, x+13, y)
            role = "route" if text == "Trail" else text.lower()
            samples = [d for d in drawings if math.dist(d["rect"], expected) < .10
                       and d["items"][0][0] == "l" and _paint(d, role, palette, weight=weights[text],
                           dash=(3, 1.5) if symbols == "diamond" and text == "Contour" else ())]
            if symbols and text == "Contour" and samples:
                from .pipelines import contour
                contour(samples[0], symbols, key=True)
        elif text == "Stop":
            cx = x + (6.5 if folio else 6)
            expected = (cx-4, y-4, cx+4, y+4)
            samples = [d for d in drawings if math.dist(d["rect"], expected) < .10
                       and d["items"][0][0] == ("l" if symbols == "diamond" else "c")
                       and _paint(d, "ink", palette)]
        else:
            centre = y if folio else y-.5
            expected = (x, centre-4.5, x+13, centre+4.5)
            samples = [d for d in drawings if math.dist(d["rect"], expected) < .10
                       and d["items"][0][0] == "re" and _paint(d, text.lower(), palette)]
            if folio and text == "Water":
                require(samples and _paint(samples[0], "stream", palette, weight=.8), "Missing water key rim")
        require(len(samples) == 1, f"Missing or mismatched {text} symbol")


def verify(page, position, left, width, height, palette, number, count, title, symbols=None):
    """Check actual text and graphic operators, regardless of producer metadata."""
    top, bottom = position.top, position.top+height
    margins = [s for s in page.marks.spans if s["text"].strip() and not top < s["origin"][1] < bottom]
    labels = [" ".join(s["text"].split()) for s in margins]
    require(all(labels.count(label) == 1 for label in (title, "Grid north up", "Synthetic test data",
            "Fictional geography / Not for navigation")), "Missing heading, orientation or attribution")
    require(not re.search(r"\b(folio|frieze|alpine|classic|transit|field)\b", " ".join(labels), re.I),
            "Exposed treatment name")
    if width == 342:
        ordinal = (f"Sheet {number:02} of {count:02}" if position.name == "folio"
                   else f"SHEET {number:02} / {count:02}")
        require(ordinal in labels, "Incorrect sheet ordinal")
    else:
        require(any(" to " in label for label in labels), "Missing endpoint pair")
    require(not any(a["bbox"].intersects(b["bbox"]) for a, b in combinations(margins, 2)),
            "Overlapping marginal text")
    drawings = page.get_drawings()
    _legend(margins, drawings, position, left, palette, symbols)
    frame = Rect(left, top, left+width, bottom)
    if position.name == "folio":
        _casing(drawings, palette, "road", 1.5, "ink", 2.75)
        _shores(drawings, palette, frame)
    else:
        _rulers(drawings, palette, frame, position.bar)
        _casing(drawings, palette, "stream", 1.1, "paper", 2.15)
        band = (left, 36, left+width, 68)
        require(any(math.dist(d["rect"], band) < .05 and _paint(d, "ink", palette) for d in drawings)
                and any(s["text"] == title and s["color"] == int(palette["paper"][1:], 16)
                        and s["bbox"] in Rect(band) for s in margins), "Incorrect reversed title band")
