"""Twelve scored landscapes and four separate practice areas. Run once in an empty fixture directory.

Build in projected metres to preserve page fit and feature spacing. Each
landscape has its own channel bends, catchments, water levels, crossing roads,
terrain, stop names and trail alignment. No source files or network required.
"""
from dataclasses import dataclass
from math import cos, pi, sin, tau
from pathlib import Path
import json

from pyproj import Transformer

WGS84 = Transformer.from_crs(32626, 4326, always_xy=True)


@dataclass(frozen=True)
class Landscape:
    slug: str
    length: int
    channel: tuple  # Northings at regularly spaced stations along the valley
    water: tuple  # Half widths at regularly spaced stations along the valley
    side: int  # Bank followed by the trail
    offsets: tuple  # Distances inland
    spacing: int  # Typical horizontal distance between contours
    brooks: int
    groves: int
    roads: tuple  # Fractions of total length
    stops: str


LANDSCAPES = (
    Landscape("reed-fen", 3520, (-230, 120, 60, -280, 0), (80, 140, 40, 175, 75, 60),
              1, (315, 500, 280, 520, 390), 315, 11, 6, (.26,),
              "Rush End|Weir|Avocet|Peat Way|Sedge|Stilt|Crane Bay|Heron"),
    Landscape("basalt-cut", 3680, (240, 90, -430, -160, 210, -350), (32, 23, 38, 29),
              -1, (470, 230, 435, 305, 200, 415), 96, 5, 10, (.13, .72),
              "Chalk|Axle|Kiln|Blackcap|Cinder|Grit|Scree|Flume"),
    Landscape("willow-sound", 3860, (340, 210, -10, -190), (735, 560, 425, 130, 42),
              -1, (280, 520, 290, 300, 600), 205, 7, 16, (.86,),
              "Ferry|Dock|Skerry|Shingle|Sand Bar|Dune|Seal Cove|Pier"),
    Landscape("mica-pass", 3780, (-510, -170, 35, -90, 330, 460), (35, 54, 23, 25, 20),
              1, (580, 230, 400, 195, 450, 300), 104, 6, 12, (.2, .54, .83),
              "Slate|Cairn|Crag|Bracken|Gravel|Saddle|Spire|Ledge"),
    Landscape("tarn-bowl", 3600, (0, 240, -50, 170, -280), (25, 40, 450, 390, 40, 20),
              -1, (440, 390, 180, 515, 330), 145, 9, 8, (.13,),
              "Jack Pine|Perch|Fir End|Rook|Bay Path|Birch|Tern|Mist"),
    Landscape("linden-park", 3820, (-280, 125, 390, 255, -80), (54, 37, 205, 31, 70, 38),
              1, (355, 290, 420, 510, 320, 570), 255, 5, 18, (.1, .4, .69, .87),
              "Arch|West Lawn|Court|Folly|Pavilion|Green|Beech|East Gate"),
    Landscape("salt-marsh", 5240, (300, 45, 280, 320, 50, -275), (20, 75, 45, 115, 270, 570),
              -1, (230, 485, 230, 385, 300, 530, 330), 350, 16, 8, (.14, .41),
              "Sea Gate|Mussel|Spit|Clam Bed|Curlew|Dry Pool|Jetty|Hull|Kelp|Flood"),
    Landscape("granite-spur", 5720, (600, 280, 460, 100, -390, -470), (70, 55, 26, 28, 31, 25),
              1, (230, 600, 310, 460, 540, 300, 520), 100, 10, 18, (.18, .58, .88),
              "Larch|View Rock|Anvil|Col|Notch|Loft|High Tor|Shaft|Stone Hut|Crux"),
    Landscape("silver-braid", 5460, (-180, -60, 205, -90, -40, -320, 230),
              (31, 70, 90, 28, 60, 43), 1, (330, 480, 240, 590, 210, 480), 189, 14, 19, (.33,),
              "Otter|Placer|Boulder|Fork|Salmon|Barrow|Heronry|Sluice|Wren|Lower Run"),
    Landscape("cedar-bench", 5600, (-350, -380, -280, -100, 220, 145), (45, 25, 28, 65, 48),
              -1, (580, 260, 485, 330, 560, 190), 125, 8, 29, (.2, .42, .62),
              "Moss|Grove|Shade|Fallen Fir|Oak Loop|Cabin|Sun Gap|Stump|Fern|Hemlock"),
    Landscape("frost-lakes", 5780, (10, -180, 0, 290, 50, -185),
              (54, 300, 30, 42, 390, 170, 30, 280, 32), 1,
              (430, 300, 230, 455, 285, 305), 115, 9, 12, (.3, .79),
              "Floe|Rime|Cove|Sleet|Snow Camp|Haven|Blue Pool|Moraine|Ice Wall|Drift"),
    Landscape("elm-hills", 5380, (-110, 120, -140, -250, 25, -90), (120, 32, 50, 28, 140),
              -1, (350, 630, 220, 540, 280, 460), 182, 6, 24, (.1, .35, .66, .93),
              "Bramble|Bower|Lantern|Quince|Orchard|Pippin|Vine|Briar|Pasture|Berry"),
)


PRACTICE = (
    Landscape("fox-reach", 5600, (220, -440, 160, 0, -500, -200), (50, 164, 32, 80, 255, 50),
              1, (310, 280, 610, 270, 550, 290), 202, 9, 16, (.17, .59),
              "Copper Mill|Reef|Vincent|Holt|Merlin|Alder|Shale|Trellis|Badger|Salter"),
    Landscape("opal-glen", 3620, (-250, 350, 55, -290, 270), (30, 55, 112, 40, 74),
              -1, (300, 280, 410, 610, 200), 123, 6, 16, (.31, .64),
              "Magpie|Spinney|Rest|Finch|Gully|Lyre|Ford End|Vane"),
    Landscape("pine-inlet", 3700, (40, 260, -200, 22, 255), (290, 480, 130, 59, 22),
              1, (350, 235, 400, 320, 515), 182, 7, 13, (.51,),
              "Yew|Lark|Barge|Blossom|Eyrie|Fawn|Hatch|Crossing"),
    Landscape("birch-beck", 3540, (450, 300, -185, 130, 10), (90, 50, 230, 130, 44),
              -1, (550, 330, 460, 230, 580), 137, 11, 9, (.22, .76),
              "Flint|Turn|Lock|Glade|Clearing|Hemp|Tower|Wick"),
)


def practice_samples():
    for index, land in enumerate(PRACTICE, start=12):
        yield land.slug, generate(index, land)


def interpolate(values, u):
    """Join successive stations with smooth shoulders, extending at each end."""
    t = max(0, min(1, u)) * (len(values) - 1)
    i = min(int(t), len(values) - 2)
    return values[i] + (values[i + 1] - values[i]) * (.5 - .5*cos(pi*(t-i)))


def generate(index, land):
    features = []
    length = land.length
    xs = range(-1600, length + 1601, 50)
    phase = index * 2.4
    northing = 3180000 + index * 29000

    def add(key, kind, points, name=""):
        coords = [[round(v, 8) for v in WGS84.transform(500000+x, northing+y)] for x, y in points]
        if kind == "stop":
            shape, coords = "Point", coords[0]
        elif kind in ("woodland", "water"):
            shape, coords = "Polygon", [coords + coords[:1]]
        else:
            shape = "LineString"
        features.append(dict(type="Feature", id=key, properties=dict(kind=kind, name=name),
                             geometry=dict(type=shape, coordinates=coords)))

    def centre(x):
        return interpolate(land.channel, x/length) + 54*sin(x/200 + phase) + 24*sin(x/82 - phase)

    def bank(x, side):
        width = interpolate(land.water, x/length) + 9*sin(x/95-phase) + 6*sin(x/37)
        return centre(x) + side*width

    def trail(x):
        distance = interpolate(land.offsets, x/length) + 46*cos(x/125+phase) + 24*sin(x/46) + 9*cos(x/19-phase)
        return x, bank(x, land.side) + land.side*distance

    for i in range(land.groves):
        cx = (length + 1100)*((i*.618 + index*.37) % 1) - 550
        side = (-1)**(i+index)
        cy = bank(cx, side) + side * (580 + 790*sin(i*1.3+phase)**2)
        radius = 350 + 265*sin(i+phase)**2
        def edge(j):
            a = j*tau/60
            r = radius*(1 + .14*sin(a*5+i+phase) + .10*cos(12*a+phase) + .055*sin(23*a))
            return cx + r*cos(a), cy + r*sin(a)*(.5 + .4*cos(phase+i)**2)
        add(f"wood-{i}", "woodland", [edge(j) for j in range(60)])

    # Successive lines share the same spurs, with wider field spacing on benches.
    for side in (-1, 1):
        for n in range(1, 1+min(19, 2650//land.spacing)):
            def contour(x):
                base = 100 + 110*sin(x/490 + side + phase) + 35*sin(x/137+phase) + 15*cos(x/51)
                gap = land.spacing*(1 + .24*cos(x/583+phase) + .1*sin(x/174+side))
                return bank(x, side) + side * (base + n*gap)
            add(f"ridge-{'n' if side>0 else 's'}-{n}", "contour", [(x,contour(x)) for x in xs])

    add("channel", "water", [(x, bank(x,-1)) for x in xs] + [(x, bank(x,1)) for x in reversed(xs)])
    if land.slug == "silver-braid":
        for i in range(5):
            reach = [(i + j/40)*length/5 for j in range(41)]
            add(f"braid-{i}", "stream", [(x, centre(x) - sin(pi*j/40)*(235+55*cos(x/110)))
                                          for j,x in enumerate(reach)])
    for i in range(land.brooks):
        base = length*(i+.5+.19*sin(phase+i))/land.brooks
        sign = (-1)**(index+i)
        def bend(t):
            return base + 67*sin(t/110+phase) + 21*cos(t/42-i) + t*.32*cos(phase+i)
        add(f"creek-{i}", "stream", [(bend(t), centre(bend(0))+sign*t) for t in range(0,2700,40)])

    opposite = -land.side
    add("bank-road", "road", [(x,bank(x,opposite) + opposite*(450 + 156*cos(x/632 + phase))) for x in xs])
    for i, location in enumerate(land.roads):
        add(f"crossing-{i}", "road", [(length*location+y*.32*cos(i+phase)+93*sin(y/292+i),
                                      y) for y in range(-2700, 2701, 60)])
    names = land.stops.split("|")
    stations = [0] + [round(length*(i+.14*cos(i+phase))/(len(names)-1)) for i in range(1,len(names)-1)] + [length]
    add("route", "route", [trail(x) for x in sorted(set(range(0,length,20)) | set(stations))])
    for i, (x, name) in enumerate(zip(stations, names, strict=True)):
        key = "route-start" if i == 0 else "route-end" if x == length else f"stop-{i}"
        add(key, "stop", [trail(x)], name)
    return dict(type="FeatureCollection", features=features)


def samples():
    for index, land in enumerate(LANDSCAPES):
        yield land.slug, generate(index, land)


def encode(data):
    return (json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n").encode()


if __name__ == "__main__":
    for slug, data in (*samples(), *practice_samples()):
        with (Path(__file__).resolve().parents[1] / "fixtures" / (slug+".geojson")).open("xb") as stream:
            stream.write(encode(data))
