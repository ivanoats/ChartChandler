"""Fictional station, landing and waypoint guides for open-ended critique."""
from itertools import pairwise
from math import pi, sin
from pathlib import Path
from random import Random

from shapely import LineString, Polygon, box

from ..typefaces import typeface
from .challenge import WHITE, _shore
from .vector import Sheets


def _ink(code):
    return tuple(channel / 255 for channel in bytes.fromhex(code))


INK, SECONDARY, MUTED = map(_ink, ("243744", "425660", "869597"))
FRAME = (26, 70, 594, 374)
TITLES = ("City line", "Island ferries", "Ridge trail")
NAMES = (
    "Vale Pike Alder Civic Park Easton Lark Birch Apple Bank Shore Hazel Mills River Gold Stone North Ashby",
    "Cove Pearl Reef Tide Cliff Gull Point Haven Bell Buoy Outer Goat Shoal Seal Eider Kelp Salt Dune Heron",
    "Ash Sage Arch Pond Lake Pine Flint Fern Plum Moss Elm Oak Fox Rock Aspen Basin Frost Ridge Snow Finch",
)
COLORS = tuple(map(_ink, ("AE2455", "145585", "A7421C")))
WIDTHS = (5, 2.6, 2.4)


def _stops(rng, family):
    # Two short hops on either side, with room for a label above or below either end.
    left, right = rng.randint(188, 210), rng.randint(410, 432)
    a, b = rng.randint(141, 183), rng.randint(261, 303)
    if rng.choice((False, True)):
        a, b = b, a
    if family == 0:
        start = a + (left-155 if a < b else 155-left)
        end = b + (465-right if b < a else right-465)
    elif family == 1:
        start, end = rng.randint(146, 198), rng.randint(146, 198)
        a, b = rng.randint(225, 289), rng.randint(225, 289)
    else:
        start, end = rng.randint(116, 328), rng.randint(116, 328)
    return [(68, start), (left-31, a), (left+31, a), (right-31, b), (right+31, b), (552, end)]


def _transit(page, rng, stops):
    page.draw_rect(FRAME, color=None, fill=_ink("F5F6F7"))
    for x in rng.sample(range(47, 527, 32), 7):
        y = rng.choice(range(92, 320, 25))
        page.draw_rect((x, y, x+rng.choice((32, 64)), y+50), color=None, fill=_ink("D9EAE3"))
    for x in range(47, 594, 32):
        page.draw_line((x, 70), (x, 374), color=WHITE, width=2)
    for y in range(92, 374, 25):
        page.draw_line((26, y), (594, y), color=WHITE, width=2)
    river = [(310 + 20*sin(y/41), y) for y in range(70, 375, 4)]
    banks = [(x-7, y) for x, y in river] + [(x+7, y) for x, y in reversed(river)]
    page.draw_polyline(banks, color=None, fill=_ink("BEDFEA"), close_path=True)
    course = []
    for (x, y), (u, v) in pairwise(stops):
        course.append((x, y))
        if y != v:
            bend = min(u-x-56, abs(y-v))
            first = (x+u-bend)/2
            turn = first+bend, y+bend*(1 if v > y else -1)
            course.extend([(first, y), turn])
            if turn[1] != v:
                course.append((turn[0], v))
    return [*course, stops[-1]]


def _ferry(page, rng, stops):
    page.draw_rect(FRAME, color=None, fill=_ink("D2EAF0"))
    course = []
    for (x, y), (u, v) in pairwise(stops):
        course.extend([(x, y), (x+31, y), (u-31, v)] if y != v else [(x, y)])
    course.append(stops[-1])
    # Reserve a clear shipping channel and distribute small islets outside it.
    occupied = [LineString(course)]
    for i, (x, y) in enumerate(stops):
        side = -1 if i % 2 else 1
        phase = rng.random()*6
        coast = list(_shore(x, y, rng.randint(19, 24), rng.randint(18, 24), phase))
        shoreward = min if side > 0 else max
        edge = shoreward(v for _, v in coast)
        for scale, fill, color in ((1.23, "E8F6F9", None), (1, "F6F0D9", _ink("6C938D")), (.65, "D8E1C5", None)):
            ring = [(x + (u-x)*scale, y + (v-y)*scale + y-edge) for u, v in coast]
            if scale > 1:
                occupied.append(Polygon(ring))
            page.draw_polyline(ring, fill=_ink(fill), color=color, width=.8, close_path=True)
    frame = box(*FRAME)
    for _ in range(27):
        ring = list(_shore(rng.randint(34, 586), rng.randint(80, 364), rng.randint(5, 33),
                           rng.randint(5, 26), rng.uniform(0, 6)))
        island = Polygon(ring)
        if frame.contains(island) and all(island.distance(other) > 7 for other in occupied):
            occupied.append(island)
            page.draw_polyline(ring, fill=_ink("F6F0D9"), color=_ink("97AE9F"), width=.8, close_path=True)
    return course


def _hike(page, rng, stops):
    page.draw_rect(FRAME, color=None, fill=_ink("F4F1DD"))
    phase = rng.uniform(0, 6)
    for _ in range(11):
        ring = list(_shore(rng.randint(115, 505), rng.randint(160, 284), rng.randint(31, 74),
                           rng.randint(30, 74), rng.uniform(0, 6)))
        page.draw_polyline(ring, fill=_ink("DFE8CA"), color=None, close_path=True)
    # Nested contour lines follow each flank of a single valley.
    creek = [(310 + 23*sin(y/38+phase) + 6*sin(y/13), y) for y in range(70, 375, 4)]
    for side in (-1, 1):
        for step in range(1, 32):
            line = []
            for x, y in creek:
                grade = 1 + .11*sin(y/35+side) + .05*sin(y/16+phase)
                rise = 9*step*grade + 10*sin(y/20+step/4)
                line.append((x + side*(13+rise), y))
            lines = box(*FRAME).intersection(LineString(line))
            for part in getattr(lines, "geoms", [lines]):
                if part.length:
                    page.draw_polyline(part.coords, color=_ink("C4BB94"), width=.75 if step % 5 == 0 else .4)
    brook = [(x+rng.uniform(-2, 2), y) for x, y in creek]
    page.draw_polyline(brook, color=_ink("5799B5"), width=1.4)
    course = []
    for (x, y), (u, v) in pairwise(stops):
        phase = rng.uniform(0, 6)
        for i in range(32):
            t = i/32
            # Keep the path tangent to each marker and clear of its label.
            along = min(1., max(0., (t*(u-x)-24)/(u-x-48)))
            height = y+(v-y)*along**2*(3-2*along)
            twist = 2*sin(4*pi*t) + sin(7*pi*t)
            course.append((x+t*(u-x), height+twist+sin(pi*t)*sin(2*pi*t+phase)*2))
    return [*course, stops[-1]]


def _guide(page, family, seed, stops):
    color, weight = COLORS[family], WIDTHS[family]
    title = typeface("Strong" if family == 0 else "Title")
    font = typeface("Sans")
    page.text(26, 51, TITLES[family], title, 23, INK)
    page.text(499, 49, ("RAIL   /   LOCAL", "SEA   /   LOCAL", "WALK   /   LOCAL")[family],
              typeface("Strong"), 10, color)
    course = (_transit, _ferry, _hike)[family](page, Random(seed), stops)
    page.draw_polyline(course, color=WHITE, width=weight+2, line_join=1)
    page.draw_polyline(course, color=color, width=weight, line_join=1)
    page.draw_rect(FRAME, color=_ink("BBC7C8"), width=.5)
    page.draw_line((26, 402), (55, 402), color=color, width=weight)
    page.text(63, 406, ("Rail line", "Ferry route", "Footpath")[family], font, 10, INK)
    page.draw_circle((153, 402), 4, color=INK, fill=WHITE, width=2)
    page.text(166, 406, ("Station", "Landing", "Waypoint")[family], font, 10, INK)
    page.text(437, 406, "Fictional guide    /    Not to scale", font, 10, SECONDARY)


def render_pair(folder: Path, seed: int, kind: str) -> None:
    """The low six-way slot crosses family and side. Share the base sheet between treatments."""
    if kind not in ("association", "contrast") or any(folder.iterdir()):
        raise ValueError("Expected an empty folder and association or contrast")
    family = seed % 3
    rng = Random(seed)
    stops = _stops(rng, family)
    names = rng.sample(NAMES[family].split(), 6)
    secondary = rng.sample(range(6), 2)
    target = rng.choice((1, 2)) + 2*(seed//3 % 2)
    offsets = [rng.randint(16, 19) for _ in names]
    font = typeface("Strong")
    for filename, change in (("clean.pdf", None), ("altered.pdf", kind)):
        page = Sheets(folder / filename, TITLES[family], font, (620, 440), neutral=True)
        page.start()
        _guide(page, family, seed, stops)
        for i, ((x, y), name) in enumerate(zip(stops, names, strict=True)):
            page.draw_circle((x, y), 4, color=INK, fill=WHITE, width=2)
            color = SECONDARY if i in secondary else INK
            side = -1 if i % 2 else 1
            center, center_y = x, y+side*offsets[i]
            if i == target and change == "association":
                center += 28.5 if i in (1, 3) else -28.5
                center_y = y + side*23
            if i == target and change == "contrast":
                color = MUTED
            half = font.text_length(name, 12)/2
            page.draw_rect((center-half-2, center_y-8, center+half+2, center_y+8), color=None, fill=WHITE)
            page.text(center-half, center_y+3.5, name, font, 12, color)
        page.canvas.save()
