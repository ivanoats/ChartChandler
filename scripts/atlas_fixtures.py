"""Generate fictional valleys in an invented UTM test area."""
import argparse
import json
from math import exp, sin, cos, tau
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, Polygon

ROOT = Path(__file__).resolve().parents[1]
WGS84 = Transformer.from_crs(32626, 4326, always_xy=True)


def valley(length, northing, phase, places, *, tributaries=None):
    features = []

    def add(key, kind, pts, name=""):
        coords = [[round(v, 9) for v in WGS84.transform(500000 + x, northing + y)] for x,y in pts]
        if kind == "stop":
            shape, coords = "Point", coords[0]
        elif kind in ("woodland", "water"):
            assert Polygon(coords).is_valid
            shape, coords = "Polygon", [coords + coords[:1]]
        else:
            assert LineString(coords).is_simple
            shape = "LineString"
        features.append(dict(type="Feature", id=key, properties=dict(kind=kind, name=name),
                             geometry=dict(type=shape, coordinates=coords)))

    def centre(x):
        return 238*sin(x/605+phase) + 94*sin(x/171+phase) + 25*cos(x/68)

    def bank(x, side):
        width = 27 + 135*exp(-((x/length-.62)/.072)**2) + 7*sin(x/44) + 3*sin(x/12)
        return centre(x) + side*width

    xs = range(-1200, length+1201, 40)
    for i in range(18):
        cx, cy = (length+1600)*((i*.618)%1)-800, (-1)**i*(850 + 580*sin(i*1.35)**2)
        def edge(j):
            a = j*tau/84
            r = 1 + .12*sin(a*5+i) + .08*cos(13*a+i) + .05*sin(27*a)
            return cx + 530*r*cos(a), cy + 400*r*sin(a)
        add(f"grove-{i}", "woodland", [edge(j) for j in range(84)])

    for side in (-1, 1):
        for i in range(1, 17):
            def height(x):
                u = i/16
                slope = i*136 + 110*sin(i*.58+x/370) + 32*cos(x/118+i*.85)
                return centre(x)*(1-u) + side*(220+slope+18*sin(x/29+i))
            add(f"slope-{'s' if side<0 else 'n'}-{i}", "contour", [(x,height(x)) for x in xs])

    add("river", "water", [(x, bank(x,-1)) for x in xs] +
        [(x, bank(x,1)) for x in reversed(xs)])
    if tributaries is None:
        for i in range(10):
            base, sign = length*(i+.4)/10, (-1)**i
            add(f"brook-{i}", "stream", [(base+52*sin(t/75)+16*sin(t/24)+t*.19,
                 centre(base)+sign*t) for t in range(0,2200,24)])
    else:
        for i, (base, sign, drift, fork) in enumerate(tributaries):
            def brook(t):
                return (base + drift*t + 42*sin(t/90+i) + 11*sin(t/21), centre(base) + sign*t)
            add(f"brook-{i}", "stream", [brook(t) for t in range(0, 2200, 20)])
            if fork:
                x, y = brook(260)
                add(f"fork-{i}", "stream", [(x + fork*t + 23*sin(t/52), y + sign*t)
                                             for t in range(0, 1560, 20)])
    add("valley-road", "road", [(x,centre(x)*.68 - 460 + 107*cos(x/470)) for x in xs])
    add("pass-road", "road", [(length*.31+y*.23+113*sin(y/401),y) for y in range(-2200,2200,50)])
    def trail(x):
        return (x, centre(x)*.84 + 394 + 97*sin(x/251+phase)+36*sin(x/48)+12*cos(x/16))
    vertices = sorted(set(range(0,length+1,20)) | {x for x,_ in places})
    add("route", "route", [trail(x) for x in vertices])
    for i,(x,name) in enumerate(places):
        key = "route-start" if x == 0 else "route-end" if x == length else f"stop-{i}"
        add(key,"stop",[trail(x)],name)
    return dict(type="FeatureCollection",features=features)


def samples():
    yield "copper-vale", valley(3600, 3550000, .2, [
        (0, "Mill Gate"), (540, "Aspen Terrace"), (700, "Quarry Steps"), (1220, "Copper Ford"),
        (1810, "Rail Cut"), (2330, "Pine Flats"), (2940, "Gull Point"), (3600, "North Bluff")])
    yield "juniper-wash", valley(5800, 3760000, 2.2, [
        (0,"Willow Draw"), (610,"Sandstone Bend"), (1050,"Split Rock"), (1600,"Fox Spring"),
        (2480,"Raven Ridge"), (2640,"Rim Spur"), (3180,"Sage Hollow"), (3930,"Dry Gulch"),
        (4510,"Mule Creek"), (5080,"Mesa View"), (5800,"Juniper Pass")])


def stream_samples():
    """Two public development tasks with different stream spacing and junctions."""
    yield "alder-fork", valley(3760, 3980000, 4.1, [
        (0, "Dawn Gate"), (480, "Alder Bend"), (990, "West Shelf"), (1440, "Beech Run"),
        (2110, "Bow Bridge"), (2550, "Pond Cut"), (3130, "East Shelf"), (3760, "Slate Rim")],
        tributaries=[(130, 1, .12, .58), (760, -1, .24, 0), (900, 1, -.1, .46),
                     (1710, 1, -.28, 0), (2200, -1, -.12, -.4), (2400, 1, .1, -.54),
                     (3010, 1, .28, 0), (3490, -1, -.27, 0)])
    yield "basalt-brook", valley(5160, 4100000, .95, [
        (0, "Lava Gate"), (580, "Pika Den"), (1260, "High Arch"), (1850, "Fern Steps"),
        (2270, "Scree Fan"), (2940, "Fern Ford"), (3640, "Black Pool"), (4380, "Crow Cut"),
        (5160, "Low Arch")],
        tributaries=[(260, 1, -.42, 0), (690, 1, -.25, 0), (1320, -1, -.28, 0), (1650, 1, .25, 0),
                     (2480, 1, .13, 0), (2870, -1, .22, 0), (3120, 1, -.1, 0), (3650, 1, .07, 0),
                     (4090, -1, .31, 0), (4250, 1, .16, 0), (4980, 1, .35, 0)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--streams", action="store_true", help="Generate the separate stream placement tasks")
    for slug, data in (stream_samples() if parser.parse_args().streams else samples()):
        with (ROOT / "fixtures" / (slug+".geojson")).open("x") as stream:
            json.dump(data, stream, separators=(",",":"), allow_nan=False)
            stream.write("\n")
