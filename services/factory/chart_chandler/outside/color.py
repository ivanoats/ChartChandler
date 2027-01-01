"""Contrast and color-vision measurements on rendered pixels."""
import numpy as np
from PIL import Image

from ..evaluate.color import delta_e00
from ..evaluate.registry import _SIMULATIONS, _lab

VISION = {"protan": "reduced red sensitivity", "deutan": "reduced green sensitivity",
          "tritan": "reduced blue sensitivity"}


def linear(rgb):
    rgb = np.asarray(rgb, float) / 255
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def luminance(rgb):
    return linear(rgb) @ (.2126, .7152, .0722)


def contrast(first, second):
    """WCAG contrast ratio. Either side may be an array of colors."""
    a, b = luminance(first), luminance(second)
    return (np.maximum(a, b) + .05) / (np.minimum(a, b) + .05)


def dominant(pixels):
    """Mean of the fullest color bin, so antialiased edges do not shift the ground."""
    pixels = np.asarray(pixels).reshape(-1, 3)
    bins = (pixels.astype(int) // 16) @ (256, 16, 1)
    return pixels[bins == np.bincount(bins).argmax()].mean(0)


def over(ink, alpha, ground):
    return np.asarray(ink, float) * alpha + np.asarray(ground, float) * (1 - alpha)


def hex_color(rgb):
    return "#" + bytes(int(round(float(c))) for c in rgb).hex()


def simulate(image, kind):
    """Full-severity simulation, or the luminance alone for a grayscale copy."""
    pixels = np.asarray(image.convert("RGB"))
    light = linear(np.arange(256)).astype(np.float32)[pixels]
    matrix = [(.2126, .7152, .0722)] * 3 if kind == "gray" else _SIMULATIONS[kind]
    light = np.clip(light @ np.asarray(matrix, np.float32).T, 0, 1)
    coded = np.where(light <= .0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - .055)
    return Image.fromarray(np.round(coded * 255).astype(np.uint8))


def confusable(colors, *, apart=15, close=6):
    """Pairs that look distinct normally and nearly the same in a red or green simulation."""
    pairs = []
    for i, first in enumerate(colors):
        for second in colors[i + 1:]:
            distance = {name: delta_e00(_lab(first, matrix), _lab(second, matrix))
                        for name, matrix in _SIMULATIONS.items()}
            kind = min(("protan", "deutan"), key=distance.get)
            if distance["unaltered"] >= apart and distance[kind] < close:
                pairs.append((first, second, kind, distance["unaltered"], distance[kind]))
    return pairs
