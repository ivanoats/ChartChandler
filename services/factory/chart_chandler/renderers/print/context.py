"""Fictional point guides for testing geographic grouping at a fixed label offset."""
from itertools import pairwise
from math import pi, sin
from pathlib import Path
from random import Random

from shapely import LineString, Polygon, box

from ..typefaces import typeface
from .challenge import _shore
from .vector import Sheets


def _ink(code):
    return tuple(v / 255 for v in bytes.fromhex(code))


DARK, WHITE = _ink("243744"), _ink("FFFFFF")
FRAME = (26, 66, 434, 266)
FAMILIES = {
    "island": ("Island waters", "Beacon", _ink("F6F0D9"), _ink("6C938D")),
    "woodland": ("Woodland hills", "Lookout", _ink("C5DBBD"), _ink("658766")),
}
NAMES = "Cove Tide Fern Glen Reed Lake Elm Ash Bell Iris Gull Lark Vine Pine".split()


def _patch(seed, extended):
    """One half in local points. Reflect this outline for the opposite candidate."""
    rng = Random(seed)
    if extended:
        front = [(-13, 5), (-6, 11), (4, 10), (13, 12), (22, 13),
                 (25, 20), (24, 26), (26, 32), (23, 38), (17, 39),
                 (12, 43), (6, 44), (-2, 41), (-10, 43), (-16, 40),
                 (-23, 39), (-31, 34), (-32, 27), (-36, 23), (-42, 17)]
    else:
        front = [(-18, -2), (-18, 0), (-17, 2), (-18, 4), (-19, 6),
                 (-21, 8), (-24, 9), (-27, 9), (-29, 10), (-30, 11),
                 (-32, 11), (-34, 10), (-36, 9), (-38, 9), (-39, 9),
                 (-40, 9), (-41, 8), (-42, 7.3), (-43, 6.9), (-44.5, 6.7)]
    # Share the flank behind the marker, changing only the reach toward the name.
    rim = [(-46, 7), (-50, 4), (-48, -2), (-51, -7), (-47, -12),
           (-46, -17), (-39, -18), (-31, -15), (-26, -16), (-21, -12), (-19, -6)]
    points = [(x+rng.uniform(-.35, .35), y+rng.uniform(-.35, .35)) for x, y in rim + front]
    # Round corners on all shapes with the same subdivision and vertex count.
    return [(x+t*(u-x), y+t*(v-y)) for (x, y), (u, v) in pairwise([*points, points[0]])
            for t in (.25, .75)]


def _terrain(page, rng):
    phase = rng.uniform(0, 6)
    bank = rng.choice((85, 375))
    stream = [(bank+19*sin(y/32+phase)+4*sin(y/11), y) for y in range(66, 267, 4)]
    # Space each flank of the valley between the stream and its frame edge.
    for edge in (26, 434):
        count = round(abs(bank-edge)/13)
        for i in range(1, count):
            t = i/count
            points = []
            for x, y in stream:
                offset = 6*sin(pi*t)*sin(y/18+i*.21+phase)
                points.append((x+(edge-x)*t+offset, y))
            page.draw_polyline(points, color=_ink("C8BFA4"), width=.7 if i % 5 == 0 else .35)
    page.draw_polyline(stream, color=_ink("80B3C2"), width=1.7)
    return LineString(stream)


def _landscape(page, seed, family, mid, y):
    rng = Random(seed)
    island = family == "island"
    page.draw_rect(FRAME, color=None, fill=_ink("D2EAF0" if island else "F6F2E1"))
    occupied = [box(mid-56, y-47, mid+56, y+47)]
    if not island:
        occupied.append(_terrain(page, rng))
    frame = box(*FRAME)
    for _ in range(48):
        ring = list(_shore(rng.randint(34, 426), rng.randint(77, 255), rng.randint(6, 40),
                           rng.randint(6, 27), rng.uniform(0, 6)))
        patch = Polygon(ring)
        if frame.contains(patch) and all(patch.distance(other) > 6 for other in occupied):
            occupied.append(patch)
            page.draw_polyline(ring, color=_ink("90AAA5" if island else "94AE8E"),
                               fill=_ink("F4EED7" if island else "D1E1C7"), width=.65, close_path=True)


def _guide(page, seed, family, extended, mid, y, center, name):
    title, symbol, fill, edge = FAMILIES[family]
    page.start()
    page.text(26, 48, title, typeface("Title"), 23, DARK)
    _landscape(page, seed, family, mid, y)
    page.draw_rect(FRAME, color=_ink("BBC7C8"), width=.5)
    vertical = 1 if seed % 2 else -1
    for side, sign in (("left", 1), ("right", -1)):
        ring = [(mid+sign*u, y+vertical*v) for u, v in _patch(seed, extended == side)]
        page.draw_polyline(ring, color=edge, fill=fill, width=.8, close_path=True)
    for x in (mid-31, mid+31):
        page.draw_circle((x, y), 4, color=DARK, fill=WHITE, width=2)
    font = typeface("Strong")
    half = font.text_length(name, 12) / 2
    top = y + vertical*23
    page.draw_rect((center-half-2, top-8, center+half+2, top+8), color=None, fill=WHITE)
    page.text(center-half, top+3.5, name, font, 12, DARK)
    page.draw_circle((31, 294), 4, color=DARK, fill=WHITE, width=2)
    page.text(43, 298, symbol, typeface("Sans"), 10, DARK)
    page.text(278, 298, "Fictional guide    /    Not to scale", typeface("Sans"), 10, _ink("425660"))
    page.canvas.save()


def render(folder: Path, seed: int, family: str, target: str, control: bool):
    """Generate a matched triplet or one aligned control in an empty folder."""
    if family not in FAMILIES or target not in ("left", "right") or type(control) is not bool or any(folder.iterdir()):
        raise ValueError("Expected a map family, side, control flag and an empty folder")
    rng = Random(seed)
    mid, y, name = rng.randint(188, 272), rng.randint(140, 192), rng.choice(NAMES)
    center = mid + (31 if control else 2.5) * (-1 if target == "left" else 1)
    variants = {"neutral": None}
    if not control:
        variants.update(supporting=target, opposing="right" if target == "left" else "left")
    for key, extended in variants.items():
        page = Sheets(folder / f"{key}.pdf", FAMILIES[family][0], typeface("Strong"), (460, 330), neutral=True)
        _guide(page, seed, family, extended, mid, y, center, name)
