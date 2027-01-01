"""Generate matched synthetic trail plates. No measurements or answers leave the printer."""
from math import cos, pi, sin
from pathlib import Path
from random import Random

from shapely.geometry import LineString, MultiPoint, Polygon, box

from ..atlas import Label
from ..typefaces import typeface
from .vector import Sheets

INK = (.11, .21, .23)
PAPER = (.995, .985, .95)
WHITE = (1, 1, 1)
LAKE = (.65, .83, .9)
STROKES = {"stream": ((.12, .46, .68), 1.1), "road": ((.54, .39, .28), 1.5),
           "route": ((.75, .17, .13), 2.5)}
FRAME = (30, 78, 590, 388)
TREES = "Rowan Holly Maple Ash Aspen Linden Hazel Plum Tulip Birch Pine Elm Laurel".split()
PLACES = "Vale Hill Knoll Tarn Falls Rise Fen Dell Glen Arch Gap Tor Rest Gate".split()


def _shore(x, y, rx, ry, phase):
    """A ring with irregular lobes, also used for the hill contours."""
    for i in range(60):
        t = pi * i / 30
        r = 1 + .11 * cos(3*t + phase) + .07 * sin(5*t - phase)
        yield x + rx * r * cos(t), y + ry * r * sin(t)


def _terrain(page, seed):
    rng = Random(seed)
    frame = box(*FRAME)
    for i in range(8):
        x, y = 100 + (i // 2)*141 + rng.uniform(-7, 7), rng.uniform(80, 385)
        rx, ry = rng.uniform(37, 51), rng.uniform(40, 88)
        phase = rng.uniform(0, 6)
        if i % 2:
            wood = frame.intersection(Polygon(_shore(x, y, rx, ry, phase)))
            for part in getattr(wood, "geoms", [wood]):
                page.draw_polyline(part.exterior.coords, color=None, fill=(.87, .91, .81), close_path=True)
        else:
            for j in range(1, 7):
                ring = Polygon(_shore(x, y, rx*j/5, ry*j/5, phase))
                lines = frame.intersection(ring.exterior)
                for line in getattr(lines, "geoms", [lines]):
                    if line.length:
                        page.draw_polyline(line.coords, color=(.81, .77, .66), width=.43)


def _line(rng, x, y, side, direction, role):
    """A pass road or creek bending close to the path from either side."""
    step = 6 if role == "stream" else 25
    phase = rng.uniform(0, 6)
    offset = rng.uniform(28, 37)
    slope = rng.uniform(.5, .9)
    for top in [*range(78, 388, step), 388]:
        bend = offset + slope * (y - top) * direction + 8 * sin((top-y)/19 + phase)
        if role == "stream":
            bend += rng.uniform(-3, 3)
        yield x + side * 48 * sin(bend/50), top


def _geography(rng, stops):
    # No feature depends on the requested change. Which labels can move is
    # determined only once the whole sheet is laid out.
    features = []
    roles = ["water", "road", "stream", rng.choice(["stream", "road"]), rng.choice(["water", "stream"])]
    rng.shuffle(roles)
    trail = []
    for (x, y), role in zip(stops, roles, strict=True):
        side, direction = rng.choice([-1, 1]), rng.choice([-1, 1])
        if role == "water":
            geometry = Polygon(_shore(x + 14*side, y + direction*48, 27, 37, rng.uniform(0, 6)))
        else:
            geometry = LineString(_line(rng, x, y, side, direction, role))
        features.append((role, geometry))
        trail.extend([(x - 32, y + rng.uniform(-4, 4)), (x, y), (x + 32, y + rng.uniform(-4, 4))])
    features.append(("route", LineString(trail[1:-1])))
    return features


def _placements(stop, width, size, features):
    x, y = stop
    clean, covered = [], {"stream": [], "road": [], "water": []}
    for rise in (-24, -20, 20, 24):
        for shift in (-6, 0, 6):
            label = Label(x + shift - width / 2, y + rise, width, size=size)
            mask = box(*label.backings[0])
            nearby = [(role, geom) for role, geom in features if geom.distance(mask) < 3]
            if not nearby:
                clean.append(label)
            elif len(nearby) == 1 and nearby[0][0] in covered:
                kind = nearby[0][0]
                overlap = mask.buffer(-1).intersection(nearby[0][1])
                if (overlap.area >= 75 if kind == "water" else overlap.length >= 10):
                    covered[kind].append(label)
    return clean, covered


def _plan(rng, font, kind):
    # Redraw whole landscapes if the corridor is too crowded. Never force
    # a fault by changing a feature or shrinking just one name.
    size = rng.choice([11, 14])
    for _ in range(100):
        names = [f"{a} {b}" for a, b in zip(rng.sample(TREES, 5), rng.sample(PLACES, 5), strict=True)]
        widths = [font.text_length(name, size) for name in names]
        if max(widths) > 84:
            continue
        stops = [(rng.randint(88, 92) + 110*i, rng.randint(172, 294)) for i in range(5)]
        features = _geography(rng, stops)
        dots = MultiPoint(stops)
        if any(geom.distance(dots) < 7 for _, geom in features[:-1]):
            continue
        trail = features[-1][1]
        if any(geom.distance(trail) < 3 for role, geom in features if role == "water"):
            continue
        options = [_placements(dot, width, size, features)
                   for dot, width in zip(stops, widths, strict=True)]
        candidates = {role: [i for i, (_, moves) in enumerate(options) if moves[role]]
                      for role in ("stream", "road", "water")}
        if all(candidates.values()) and all(clear for clear, _ in options):
            clean = [rng.choice(clear) for clear, _ in options]
            altered = clean.copy()
            index = rng.choice(candidates[kind])
            altered[index] = rng.choice(options[index][1][kind])
            return features, stops, names, clean, altered
    raise ValueError("Could not place all trail labels")


def _legend(page, font):
    for (kind, (ink, _)), x, name in zip(STROKES.items(), (30, 133, 220), ("Stream", "Road", "Trail"), strict=True):
        page.draw_line((x, 414), (x + 21, 414), color=ink, width=3 if kind == "route" else 1.8)
        page.text(x + 28, 418, name, font, 11, INK)
    page.draw_rect((300, 409, 318, 419), color=None, fill=(.64, .82, .89))
    page.text(325, 418, "Lake", font, 11, INK)
    page.text(421, 418, "Fictional terrain   /   Not for navigation", font, 10, INK)


def render_pair(folder: Path, seed: int, kind: str) -> None:
    """Draw one trail with two placements of one name. Use a fresh directory."""
    if kind not in ("stream", "road", "water") or any(folder.iterdir()):
        raise ValueError("Expected an empty folder and stream, road or water")
    rng = Random(seed)
    font = typeface("Strong")
    title = rng.choice(("Wind", "Rain", "Silver", "Otter", "Hare", "Bear", "Fox", "Oak", "Blue", "Long"))
    title += rng.choice(("wood", "field", "ridge", "haven", "bank", "down", "stone", "brook", "mead"))
    title += rng.choice((" Way", " Trail", " Walk", " Path"))
    features, stops, names, clean, altered = _plan(rng, font, kind)
    for filename, labels in (("clean.pdf", clean), ("altered.pdf", altered)):
        page = Sheets(folder / filename, title, font, (620, 449), neutral=True)
        page.start()
        page.draw_rect((0, 0, 620, 449), color=None, fill=PAPER)
        page.text(29, 56, title, typeface("Title"), 29, INK)
        page.text(438, 52, "WALKING GUIDE    /    NORTH UP", font, 9, INK)
        page.draw_rect(FRAME, color=None, fill=(.97, .95, .89))
        _terrain(page, seed)
        for role, geom in features:
            if role == "water":
                page.draw_polyline(geom.exterior.coords, color=None, fill=LAKE, close_path=True)
            else:
                color, width = STROKES[role]
                if role == "route":
                    page.draw_polyline(geom.coords, color=PAPER, width=5, line_join=1)
                page.draw_polyline(geom.coords, color=color, width=width, line_join=1)
        for stop in stops:
            page.draw_circle(stop, 4, color=INK, width=1.8, fill=PAPER)
        for name, label in zip(names, labels, strict=True):
            page.draw_rect(label.backings[0], color=None, fill=WHITE)
            page.text(label.x, label.baseline, name, font, label.size, INK)
        page.draw_rect(FRAME, color=(.62, .65, .58), width=.6)
        _legend(page, typeface("Sans"))
        page.canvas.save()
