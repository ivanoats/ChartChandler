"""Color differences for flat reference swatches in atlas planning."""
from math import atan2, cos, degrees, exp, hypot, isclose, radians, sin, sqrt


def _chroma_weight(chroma):
    power = chroma**7
    return sqrt(power / (power + 25**7))


def delta_e00(first, second):
    """CIEDE2000 between two Lab triples, kL = kC = kH = 1.

    Hue angles are in degrees throughout. See Sharma, Wu & Dalal (2005),
    https://doi.org/10.1002/col.20070, equations 1–22.
    """
    light1, a1, b1 = first
    light2, a2, b2 = second
    mean_chroma = (hypot(a1, b1) + hypot(a2, b2)) / 2
    correction = 1 + (1 - _chroma_weight(mean_chroma)) / 2
    a1 *= correction
    a2 *= correction
    c1, c2 = hypot(a1, b1), hypot(a2, b2)
    h1 = degrees(atan2(b1, a1)) % 360 if c1 else 0
    h2 = degrees(atan2(b2, a2)) % 360 if c2 else 0
    hue_change = h2 - h1
    mean_hue = (h1 + h2) / 2
    if not c1 or not c2:
        hue_change = 0
        mean_hue = h1 + h2
    elif abs(hue_change) > 180 and not isclose(abs(hue_change), 180, rel_tol=0, abs_tol=1e-12):
        # Take the shorter arc across zero. Keep exact opposites (including
        # machine roundoff in atan2) on the standard's 180-degree branch.
        hue_change += -360 if hue_change > 0 else 360
        mean_hue += 180 if mean_hue < 180 else -180

    hue_weight = (1 - .17 * cos(radians(mean_hue - 30))
                  + .24 * cos(radians(2 * mean_hue))
                  + .32 * cos(radians(3 * mean_hue + 6))
                  - .20 * cos(radians(4 * mean_hue - 63)))
    mean_c = (c1 + c2) / 2
    light_offset_squared = ((light1 + light2) / 2 - 50)**2
    light = (light2 - light1) / (1 + .015 * light_offset_squared / sqrt(20 + light_offset_squared))
    chroma = (c2 - c1) / (1 + .045 * mean_c)
    hue = 2 * sqrt(c1 * c2) * sin(radians(hue_change / 2)) / (1 + .015 * mean_c * hue_weight)
    rotation = -2 * _chroma_weight(mean_c) * sin(radians(60 * exp(-((mean_hue - 275) / 25)**2)))
    return sqrt(light**2 + chroma**2 + hue**2 + rotation * chroma * hue)
