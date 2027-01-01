"""Matched walking guides for studying label proximity and route prominence."""
from math import sin
from pathlib import Path
from random import Random

from shapely.geometry import LineString, MultiPoint, Polygon, box
from shapely import union_all

from ..atlas import Label
from ..typefaces import typeface
from .challenge import FRAME, INK, LAKE, PAPER, STROKES, WHITE, _shore, _terrain
from .vector import Sheets

WEAK = ((.65, .54, .49), .85)
FIRST = "Slate Rust Jade Clay Flint Pike Deer Fern Hare Kite Wolf Crow Heron Wren Swift".split()
LAST = "Run Pass Bend Cove Fork Peak Spur Crest Gate Point Bluff Rock Rise End".split()


def _route(rng, stops):
    """Short level approaches leave space for names beside the walking route."""
    trail = []
    for x, y in stops:
        trail.extend([(x - 36, y + rng.randint(-4, 4)), (x, y), (x + 36, y + rng.randint(-4, 4))])
    return LineString(trail[1:-1])


def _layout(rng, font):
    # Every landscape supports both changes, independently of the requested class.
    pair = rng.randrange(4)
    stops = [(90 + 110*i + rng.randint(-7, 7), rng.randint(159, 306)) for i in range(5)]
    midpoint = 145 + 110*pair + rng.randint(-5, 5)
    half = rng.randint(41, 46)
    y = stops[pair][1]
    stops[pair:pair+2] = [(midpoint-half, y), (midpoint+half, y)]
    names = [f"{a} {b}" for a, b in zip(rng.sample(FIRST, 5), rng.sample(LAST, 5), strict=True)]
    offsets = [rng.choice((-1, 1)) * rng.randint(17, 22) for _ in names]
    index = pair + rng.randrange(2)
    other = pair if index != pair else pair + 1
    offsets[index] = -rng.randint(17, 22)
    offsets[other] = rng.randint(17, 22)
    labels = []
    for name, (x, top), offset in zip(names, stops, offsets, strict=True):
        width = font.text_length(name, 11)
        labels.append(Label(x-width/2, top+offset, width, size=11))
    moved = labels.copy()
    source = labels[index]
    moved[index] = Label(midpoint-source.width/2, source.y, source.width, size=11)
    return stops, names, labels, moved


def _stream(rng):
    x = rng.randint(128, 492)
    phase = rng.uniform(0, 6)
    period = rng.randint(24, 54)
    points = [(x + 44*sin(top/period + phase) + rng.uniform(-4, 4), top) for top in range(78, 389, 5)]
    lake = Polygon(_shore(*points[rng.choice((9, -10))], 33, 29, phase))
    return LineString(points), lake


def _road(rng):
    start, end = rng.randint(108, 358), rng.randint(108, 358)
    phase = rng.uniform(0, 6)
    period = rng.randint(38, 97)
    return LineString((30 + i, start + (end-start)*i/560 + 27*sin(i/period + phase))
                      for i in range(0, 561, 20))


def _network(rng, route, reserved):
    # Permit distinct crossings but keep the casing from hiding long
    # stretches of either competing network.
    corridor = route.buffer(3)
    for _ in range(50):
        stream, lake = _stream(rng)
        clearance = min(stream.distance(reserved), lake.distance(reserved), lake.distance(route))
        if clearance >= 5 and corridor.intersection(stream).length <= 24:
            break
    else:
        return None
    for _ in range(50):
        road = _road(rng)
        clearance = min(road.distance(reserved), road.distance(lake))
        if clearance >= 5 and corridor.intersection(road).length <= 24:
            paths = {"stream": stream, "road": road, "route": route}
            return paths, lake
    return None


def _plan(rng, font):
    for _ in range(100):
        stops, names, labels, moved = _layout(rng, font)
        masks = union_all([box(*label.backings[0]) for label in (*labels, *moved)])
        route = _route(rng, stops)
        if route.distance(masks) < 4:
            continue
        reserved = masks.union(MultiPoint(stops).buffer(4))
        network = _network(rng, route, reserved)
        if network:
            return stops, names, labels, moved, *network
    raise ValueError("Could not draw an unobstructed walking guide")


def _key(page, styles):
    font = typeface("Sans")
    for x, role, caption in ((30, "route", "Walking route"), (153, "road", "Road"), (233, "stream", "Stream")):
        color, width = styles[role]
        page.draw_line((x, 414), (x + 24, 414), color=color, width=width)
        page.text(x + 31, 418, caption, font, 11, INK)
    page.draw_rect((325, 409, 343, 419), color=None, fill=LAKE)
    page.text(350, 418, "Lake", font, 11, INK)
    page.text(421, 418, "Fictional terrain   /   Not for navigation", font, 10, INK)


def _draw(page, paths, styles, lake):
    for role, line in paths.items():
        color, width = styles[role]
        if role == "route":
            page.draw_polyline(line.coords, color=PAPER, width=5, line_join=1)
        page.draw_polyline(line.coords, color=color, width=width, line_join=1)
    page.draw_polyline(lake.exterior.coords, color=None, fill=LAKE, close_path=True)
    _key(page, styles)


def render_pair(folder: Path, seed: int, kind: str) -> None:
    """Write two plates differing only in one label placement or one line style."""
    if kind not in ("association", "hierarchy") or any(folder.iterdir()):
        raise ValueError("Expected an empty folder and association or hierarchy")
    rng = Random(seed)
    font = typeface("Strong")
    title = rng.choice(("Pearl", "Snow", "Gold", "Wild", "Thorn", "Rose", "Mist", "Grey"))
    title += rng.choice(("combe", "moor", "water", "mere", "cliff", "wick", "grove", "marsh"))
    title += rng.choice((" Crossing", " Traverse", " Walk", " Trail"))
    stops, names, labels, moved, paths, lake = _plan(rng, font)
    for filename, change in (("clean.pdf", None), ("altered.pdf", kind)):
        page = Sheets(folder / filename, title, font, (620, 449), neutral=True)
        page.start()
        page.draw_rect((0, 0, 620, 449), color=None, fill=PAPER)
        page.text(29, 56, title, typeface("Title"), 29, INK)
        page.text(438, 52, "WALKING GUIDE    /    NORTH UP", font, 9, INK)
        page.draw_rect(FRAME, color=None, fill=(.97, .95, .89))
        _terrain(page, seed)
        styles = {**STROKES, "route": WEAK} if change == "hierarchy" else STROKES
        _draw(page, paths, styles, lake)
        for stop in stops:
            page.draw_circle(stop, 4, color=INK, width=1.8, fill=PAPER)
        placements = moved if change == "association" else labels
        for name, label in zip(names, placements, strict=True):
            page.draw_rect(label.backings[0], color=None, fill=WHITE)
            page.text(label.x, label.baseline, name, font, label.size, INK)
        page.draw_rect(FRAME, color=(.62, .65, .58), width=.6)
        page.canvas.save()
