"""Independent CIEDE2000 diagnostic for CIELAB swatches, all parametric factors one.

Sharma, Wu & Dalal (2005), doi:10.1002/col.20070. The opponent plane is
represented by complex numbers. Hue angles and arc lengths use radians.
"""
from cmath import phase
from math import cos, exp, pi, radians, sin, sqrt, tau


def _chroma_factor(chroma):
    seventh = chroma ** 7
    return sqrt(seventh / (seventh + 25 ** 7))


def _hue_arc(first, second):
    """Return signed shortest arc and its midpoint for the adjusted colors."""
    if not first or not second:
        return 0.0, phase(first or second) % tau
    arc = phase(second * first.conjugate())
    start = phase(first) % tau
    if abs(arc) == pi:
        # At exactly opposite hues use the arithmetic midpoint. A tiny
        # angular perturbation here can give the other midpoint instead.
        end = phase(second) % tau
        return end - start, (start + end) / 2
    return arc, (start + arc / 2) % tau


def delta_e00(reference, sample):
    l1, a1, b1 = reference
    l2, a2, b2 = sample
    chroma = (abs(complex(a1, b1)) + abs(complex(a2, b2))) / 2
    scale = 1.5 - 0.5 * _chroma_factor(chroma)
    first, second = complex(scale * a1, b1), complex(scale * a2, b2)
    c1, c2 = abs(first), abs(second)
    mean = (c1 + c2) / 2
    arc, h = _hue_arc(first, second)

    t = (1 - .17 * cos(h - pi/6) + .24 * cos(2*h)
         + .32 * cos(3*h + radians(6)) - .20 * cos(4*h - radians(63)))
    offset = ((l1 + l2) / 2 - 50) ** 2
    lightness = (l2 - l1) / (1 + .015 * offset / sqrt(20 + offset))
    chromaticity = (c2 - c1) / (1 + .045 * mean)
    hue = 2 * sqrt(c1 * c2) * sin(arc / 2) / (1 + .015 * mean * t)
    rotation = -2 * _chroma_factor(mean) * sin(
        pi / 3 * exp(-((h - radians(275)) / radians(25)) ** 2))
    return sqrt(lightness**2 + chromaticity**2 + hue**2 + rotation * chromaticity * hue)
