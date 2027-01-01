"""Paired synthetic walking guides with fixed symbols and varying line proximity."""
from math import cos, pi, sin
from pathlib import Path
from random import Random

from shapely import LineString, MultiPoint, Polygon, box, union_all

from ..atlas import Label
from ..typefaces import typeface
from .challenge import FRAME, INK, LAKE, PAPER, STROKES, WHITE, _shore, _terrain
from .vector import Sheets
from .visual_challenge import _key

STYLES = {**STROKES, "route": (STROKES["route"][0], 1.9)}
NAMES = "Ash Birch Corby Dell Elm Flint Glen Hurst Ivy Junco Knoll Lark Moss Nest Oak Pike Reed Snow Vale Wren".split()
STEPS = 32


def _walk(rng):
    phase = rng.uniform(0, 2*pi)
    stops = [(68 + 121*i + rng.randint(-5, 5), 230 + round(32*sin(phase + i*1.3)) + rng.randint(-7, 7))
             for i in range(5)]
    points = []
    for (x, y), (end, top) in zip(stops[:-1], stops[1:], strict=True):
        bend, dip = rng.uniform(-5, 5), rng.uniform(-2, 2)
        for i in range(STEPS):
            t = i / STEPS
            rise = bend*sin(pi*t) + dip*sin(3*pi*t)
            points.append((x + t*(end-x), y + t*(top-y) + rise))
    return stops, [*points, stops[-1]]


def _corridor(rng, walk, role, index, twin, close):
    """Sustain a close bundle on multiple legs, even without the intervention."""
    ridges = [rng.uniform(43, 64) for _ in range(5)]
    offsets = [rng.uniform(24, 49) for _ in range(4)]
    offsets[index], offsets[twin] = rng.sample(range(17, 23), 2)
    phase = rng.uniform(0, 2*pi)
    for i, (x, y) in enumerate(walk):
        leg = min(i // STEPS, 3)
        t = i/STEPS - leg
        edge = ridges[leg if t < .5 else leg+1]
        ripple = sin(x/8 + phase) + (rng.uniform(-1, 1) if role == "stream" else 0)
        bundle = leg in (index, twin)
        turn = (.25 if close else .28) if bundle else .52
        f = min(1, min(t, 1-t)/turn)
        approach = .5 + .5*cos(pi*f)
        ripple *= .17 + 1.25*approach
        displacement = offsets[leg] - (4.9 if close else 5.8) if leg == index else 0
        bottom = offsets[leg] + ripple
        a = edge*approach + bottom*(1-approach)
        b = a + 4.5 + .2*sin(x/9)
        spread = 14 + 6*sin(x/27 + phase)
        # Fan out around the bends, approaching the narrowest gap smoothly.
        b += spread * (min(1, 2*approach)**.55 if bundle else 1)
        yield x, y, a, b, displacement*(1-approach)


def _banks(rng, walk, role, side, index, twin, close):
    profiles = list(_corridor(rng, walk, role, index, twin, close))
    result = []
    for j in (2, 3):
        first, last = profiles[0], profiles[-1]
        start = (30, first[1] + side*(first[j] + rng.randint(-4, 4)))
        end = (590, last[1] + side*(last[j] + rng.randint(-4, 4)))
        a = [(p[0], p[1] + side*p[j]) for p in profiles]
        b = [(p[0], p[1] + side*(p[j]-p[4])) for p in profiles]
        result.append((LineString([start, *a, end]), LineString([start, *b, end])))
    return result


def _labels(stops, names, font, reserved, rng):
    labels = []
    for (x, y), name in zip(stops, names, strict=True):
        width = font.text_length(name, 11)
        for sign, dx in ((sign, dx) for dx in (0, -5, 5, -9, 9) for sign in rng.sample([-1, 1], 2)):
            label = Label(x + dx - width/2, y + 17*sign, width, size=11)
            if box(*label.backings[0]).distance(reserved) >= 3.5:
                labels.append(label)
                break
        else:
            return None
    return labels


def _crossing(rng, role, center):
    phase, slope = rng.uniform(0, 2*pi), rng.uniform(-.4, .4)
    step, amplitude = (5, 13) if role == "stream" else (10, 25)
    for y in range(78, 389, step):
        wiggle = rng.uniform(-2, 2) if role == "stream" else 0
        yield center + (y-230)*slope + amplitude*sin(y/37 + phase) + wiggle, y


def _branches(rng, masks, blocked):
    """Cross the valley with a feeder creek through a lake and two side roads."""
    frame = box(*FRAME)
    centers = rng.sample((124, 246, 375, 496), 3)
    branches = []
    for center, role in zip(centers, ("stream", "road", "road"), strict=True):
        for _ in range(40):
            line = LineString(_crossing(rng, role, center))
            if not frame.covers(line) or line.distance(masks) < 4:
                continue
            if role == "stream":
                point = line.interpolate(rng.choice((.085, .915)), normalized=True)
                lake = Polygon(_shore(point.x, point.y, 23, 16, rng.uniform(0, 2*pi)))
                if not frame.contains(lake) or lake.distance(blocked) < 3:
                    continue
                masks = masks.union(lake)
            if any(role == layer and line.distance(other) < 25 for layer, other, _ in branches):
                continue
            branches.append((role, line, line))
            break
        else:
            return None
    return branches, lake


def _plan(rng, seed, names, font):
    for _ in range(150):
        stops, walk = _walk(rng)
        route = LineString(walk)
        sign = rng.choice((-1, 1))
        index = seed % 4
        twin = rng.choice([i for i in range(4) if i != index])
        paths = [(role, *lines) for role, side in (("road", sign), ("stream", -sign))
                 for lines in _banks(rng, walk, role, side, index, twin, seed//4 % 2)]
        lines = [line for _, a, b in paths for line in (a, b)]
        if min(line.distance(route) for line in lines) < 3.6:
            continue
        if min(lines[j].distance(lines[j+2]) for j in (0, 1, 4, 5)) < 2.6:
            continue
        blocked = union_all([*lines, route])
        labels = _labels(stops, names, font, blocked, rng)
        if labels is None:
            continue
        masks = union_all([MultiPoint(stops).buffer(4), *(box(*label.backings[0]) for label in labels)])
        branches = _branches(rng, masks, blocked)
        if branches:
            extra, lake = branches
            return stops, labels, route, [*paths, *extra], lake
    raise ValueError("Could not isolate trail and label geometry")


def render_pair(folder: Path, seed: int, kind: str) -> None:
    """Draw the same fictional trail with a different local road or stream alignment."""
    if kind not in ("road", "stream") or any(folder.iterdir()):
        raise ValueError("Expected an empty folder and road or stream")
    rng = Random(seed)
    font = typeface("Strong")
    names = rng.sample(NAMES, 5)
    title = rng.choice(("Black", "High", "Low", "Long", "North", "West", "Red", "Stone"))
    title += rng.choice(("water", "wood", "field", "combe", "moor", "bank", "mead", "fell"))
    title += rng.choice((" Crossing", " Passage", " Walk", " Trail"))
    stops, labels, route, paths, lake = _plan(rng, seed, names, font)
    for filename, moved in (("clean.pdf", None), ("altered.pdf", kind)):
        page = Sheets(folder / filename, title, font, (620, 449), neutral=True)
        page.start()
        page.draw_rect((0, 0, 620, 449), color=None, fill=PAPER)
        page.text(29, 56, title, typeface("Title"), 29, INK)
        page.text(438, 52, "WALKING GUIDE    /    NORTH UP", font, 9, INK)
        page.draw_rect(FRAME, color=None, fill=(.97, .95, .89))
        _terrain(page, seed)
        for role, original, changed in paths:
            color, width = STYLES[role]
            line = changed if role == moved else original
            page.draw_polyline(line.coords, color=color, width=width, line_join=1)
        page.draw_polyline(lake.exterior.coords, color=None, fill=LAKE, close_path=True)
        page.draw_polyline(route.coords, color=PAPER, width=4, line_join=1)
        page.draw_polyline(route.coords, color=STYLES["route"][0], width=STYLES["route"][1], line_join=1)
        _key(page, STYLES)
        for stop in stops:
            page.draw_circle(stop, 4, color=INK, width=1.8, fill=PAPER)
        for name, label in zip(names, labels, strict=True):
            page.draw_rect(label.backings[0], color=None, fill=WHITE)
            page.text(label.x, label.baseline, name, font, label.size, INK)
        page.draw_rect(FRAME, color=(.62, .65, .58), width=.6)
        page.canvas.save()
