"""Fictional route plates for controlled, screen-only design selection."""
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from math import cos, sin, tau

from PIL import Image, ImageDraw, ImageFont

from ..typefaces import font_bytes

SIZE = (1200, 760)


def scenes():
    """Names and stop centres in route order. Coordinates are pixels from the top left."""
    return [
        dict(id="sorrel", stops=[
            ["Pike Mill", 114, 551], ["Wren Hall", 288, 394], ["Clay Gate", 480, 457],
            ["Sloe Farm", 557, 246], ["Newbridge", 733, 312], ["Willow Inn", 862, 132],
            ["Elm Bank", 1083, 229],
        ]),
        dict(id="tern", stops=[
            ["Harbor End", 936, 546], ["Crab Pier", 685, 496], ["Lily Point", 443, 585],
            ["Fox Spit", 235, 461], ["Ibis Quay", 303, 238], ["Gull Head", 567, 144],
            ["Saltern", 803, 261],
        ]),
        dict(id="topaz", stops=[
            ["Moss Lodge", 831, 107], ["Ox Pass", 576, 180], ["East Fold", 953, 303],
            ["Cairn Hollow", 626, 377], ["Black Tor", 227, 276], ["Goat Spur", 390, 488],
            ["Sage Hut", 744, 592],
        ]),
        dict(id="morrow", stops=[
            ["Pine Fort", 148, 207], ["Lock House", 344, 343], ["Rose Weir", 233, 555],
            ["Bell Dock", 533, 492], ["Sawpit", 723, 225], ["Tide Park", 928, 402],
            ["North Bluff", 1077, 138],
        ]),
    ]


@dataclass(frozen=True)
class _Plate:
    # River station (x, centre y, half-width), hill centres and radii, road,
    # one intervening bend for each leg, and label offsets from the stops.
    water: tuple
    hills: tuple
    road: tuple
    bends: tuple
    offsets: tuple


_PLATES = {
    "sorrel": _Plate(
        ((-40, 463, 21), (139, 428, 13), (259, 538, 22), (365, 513, 14),
         (430, 287, 12), (616, 435, 22), (763, 455, 20), (831, 311, 14),
         (978, 298, 17), (1069, 111, 14), (1230, 85, 20)),
        ((112, 145, 270, 212), (530, 8, 182, 175), (678, 684, 195, 146), (1195, 512, 184, 202)),
        ((-30, 286), (315, 199), (437, 406), (624, 508), (871, 418), (1192, 370), (1270, 318)),
        ((205, 518), (411, 406), (511, 313), (651, 247), (794, 173), (982, 185)),
        ((0, 44), (0, -41), (-20, 47), (0, -44), (-29, 42), (0, -43), (0, 45)),
    ),
    "tern": _Plate(
        ((372, 372, 0), (398, 356, 37), (519, 332, 77), (638, 365, 96),
         (759, 377, 64), (893, 341, 109), (958, 329, 136), (1043, 273, 194), (1290, 239, 345)),
        ((-15, 29, 359, 242), (82, 583, 136, 186), (595, -50, 242, 116), (798, 795, 385, 174)),
        ((762, -42), (278, 104), (143, 382), (287, 505), (350, 685), (555, 654), (1270, 651)),
        ((821, 491), (589, 516), (301, 555), (245, 320), (412, 151), (717, 183)),
        ((0, 43), (0, 43), (0, 42), (-48, 55), (96, 13), (0, -43), (42, -54)),
    ),
    "topaz": _Plate(
        ((-42, 565, 9), (205, 523, 7), (241, 610, 7), (498, 641, 20), (652, 469, 13),
         (750, 484, 12), (851, 405, 16), (1050, 471, 70), (1129, 578, 50), (1241, 531, 21)),
        ((303, 25, 311, 196), (49, 343, 126, 129), (523, 310, 167, 87),
         (1141, 110, 207, 244), (897, 707, 138, 170)),
        ((278, -40), (548, 46), (779, 181), (1178, 208), (1280, 49)),
        ((726, 137), (757, 277), (817, 323), (401, 327), (243, 430), (591, 513)),
        ((0, -43), (-28, -44), (0, -46), (0, 45), (0, -43), (0, 44), (0, 42)),
    ),
    "morrow": _Plate(
        ((-42, 344, 42), (129, 435, 39), (242, 472, 47), (398, 451, 42),
         (481, 238, 56), (570, 265, 51), (672, 436, 80), (824, 543, 69),
         (981, 597, 87), (1112, 284, 37), (1242, 395, 39)),
        ((-20, 614, 145, 140), (294, -64, 230, 233), (840, 14, 196, 127),
         (513, 698, 207, 125), (1282, 602, 198, 125)),
        ((-40, 34), (258, 113), (458, 182), (677, 365), (877, 300), (1045, -42)),
        ((235, 269), (325, 470), (391, 544), (605, 314), (860, 307), (980, 226)),
        ((0, -44), (-121, 11), (0, 42), (24, 51), (0, -44), (-16, 43), (0, -44)),
    ),
}


@dataclass(frozen=True)
class _Treatment:
    paper: str
    wood: str
    relief: str
    water: str
    coast: str
    road: str
    route: str
    ink: str
    face: str
    size: int
    weight: int


_STYLES = (
    _Treatment("#f7f1e3", "#ccdcb9", "#c4b18e", "#b7dce2", "#57949f", "#af9579",
               "#a3321f", "#302620", "Title", 34, 7),
    _Treatment("#f3f5f4", "#dfe8df", "#c6d2cf", "#bbe1f4", "#72aec7", "#aab3bd",
               "#692681", "#18263b", "Strong", 29, 12),
    _Treatment("#fff8e6", "#a5c7a3", "#c2ae80", "#7cb4cc", "#447f9c", "#8d7956",
               "#113d42", "#0b3535", "Sans", 32, 9),
)


def _smooth(points):
    """Round bends while retaining the exact ends of each leg."""
    for _ in range(3):
        result = [points[0]]
        for (x, y), (u, v) in pairwise(points):
            result.extend([((3*x+u)/4, (3*y+v)/4), ((x+3*u)/4, (y+3*v)/4)])
        points = [*result, points[-1]]
    return points


def _xy(points):
    return [(round(x*2), round(y*2)) for x, y in points]


def _landscape(draw, plate, palette):
    for n, (x, y, w, h) in enumerate(plate.hills):
        # Each hill has a shared irregular ridgeline, with nested contour rings.
        rim = []
        for i in range(121):
            a = tau*i/120
            r = 1 + .1*sin(4*a+n) + .05*cos(7*a) + .03*sin(11*a-n)
            rim.append((w*r*cos(a), h*r*sin(a)))
        draw.polygon(_xy((x+dx*.82, y+dy*.82) for dx, dy in rim), fill=palette.wood)
        for i in range(2, 12):
            ring = _xy((x+dx*i/10, y+dy*i/10) for dx, dy in rim)
            draw.line(ring, fill=palette.relief, width=3 if i % 5 == 0 else 1)
    bank = [(x, y-r) for x, y, r in plate.water]
    other = [(x, y+r) for x, y, r in reversed(plate.water)]
    water = _xy(_smooth(bank + other))
    draw.polygon(water, fill=palette.water, outline=palette.coast, width=4)
    road = _xy(_smooth(plate.road))
    draw.line(road, fill=palette.road, width=13)
    draw.line(road, fill="white", width=7)


def _text(draw, x, y, text, face, size, ink, halo=0):
    font = ImageFont.truetype(BytesIO(font_bytes(face)), size * 2)
    draw.text((x*2, y*2), text, font=font, anchor="mm", fill=ink, stroke_width=halo*2, stroke_fill="white")


def _stop(draw, x, y, palette):
    draw.circle((2*x, 2*y), radius=30, fill="white", outline=palette.route, width=10)


def _key(draw, palette):
    draw.rectangle((0, 1352, 2400, 1520), fill="white")
    draw.line([(0, 1352), (2400, 1352)], fill=palette.ink, width=2)
    draw.line(_xy([(67, 718), (147, 718)]), fill=palette.route, width=palette.weight*2)
    _stop(draw, 107, 718, palette)
    _text(draw, 275, 718, "Route and stops", "Strong", 26, palette.ink)
    draw.line(_xy([(467, 718), (535, 718)]), fill=palette.road, width=13)
    draw.line(_xy([(467, 718), (535, 718)]), fill="white", width=7)
    _text(draw, 593, 718, "Road", "Sans", 26, palette.ink)
    for x, fill, label in ((745, palette.water, "Water"), (971, palette.wood, "Woods")):
        draw.rectangle(_xy([(x-24, 704), (x+24, 732)]), fill=fill)
        _text(draw, x+91, 718, label, "Sans", 26, palette.ink)
    # A consistent cue in the map's upper left rather than a compass in the key.
    draw.rounded_rectangle((46, 46, 170, 248), radius=20, fill="white")
    _text(draw, 54, 47, "N", "Strong", 26, palette.ink)
    draw.polygon(_xy([(54, 68), (70, 110), (54, 100), (38, 110)]), fill=palette.ink)


def render(scene, style):
    """Render one registered scene at fixed framing and resolution, without metadata."""
    if scene not in scenes() or type(style) is not int or style not in range(len(_STYLES)):
        raise ValueError("Expected a study scene and style 0, 1 or 2")
    plate, palette = _PLATES[scene["id"]], _STYLES[style]
    image = Image.new("RGB", (SIZE[0]*2, SIZE[1]*2), palette.paper)
    draw = ImageDraw.Draw(image)
    _landscape(draw, plate, palette)
    stops = scene["stops"]
    route = []
    for (start, end), bend in zip(pairwise(stops), plate.bends, strict=True):
        route.extend(_smooth([start[1:], bend, end[1:]]))
    for width, color in ((palette.weight+7, "white"), (palette.weight, palette.route)):
        draw.line(_xy(route), fill=color, width=width*2, joint="curve")
    for (name, x, y), (dx, dy) in zip(stops, plate.offsets, strict=True):
        _stop(draw, x, y, palette)
        _text(draw, x+dx, y+dy, name, palette.face, palette.size, palette.ink, halo=3)
    _key(draw, palette)
    output = BytesIO()
    image.resize(SIZE, Image.Resampling.LANCZOS).save(output, format="PNG")
    return output.getvalue()
