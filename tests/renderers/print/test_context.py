"""Exercise the fixed-offset printer without supplying an answer key."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import ImageChops
from shapely import Polygon, box
from shapely.affinity import scale

from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.context import _patch, render


def _draw(seed, family, target="left", control=False):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        render(root, seed, family, target, control)
        return {p.stem: p.read_bytes() for p in root.iterdir()}


class ContextPrint(TestCase):
    def test_repeated_interleaved_renders_and_aligned_controls(self):
        for family in ("island", "woodland"):
            first = _draw(2, family)
            self.assertEqual(first.keys(), {"neutral", "supporting", "opposing"})
            self.assertEqual(len(set(first.values())), 3)
            self.assertNotEqual(first["neutral"], _draw(4, family)["neutral"])
            control = _draw(2, family, control=True)
            self.assertEqual(control.keys(), {"neutral"})
            self.assertNotEqual(control["neutral"], first["neutral"])
            self.assertEqual(_draw(2, family), first)

    def test_reversing_target_at_fixed_geography_moves_only_the_name(self):
        for family in ("island", "woodland"):
            for seed in (6, 9):
                left, right = (_draw(seed, family, side) for side in ("left", "right"))
                for a, b in (("neutral", "neutral"), ("supporting", "opposing"), ("opposing", "supporting")):
                    image = raster(left[a], 0, 144)
                    self.assertEqual(image.size, (920, 660))
                    diff = ImageChops.difference(image, raster(right[b], 0, 144))
                    self.assertIsNotNone(diff.getbbox())
                    x, y, u, v = diff.getbbox()
                    self.assertLessEqual(u-x, 80)
                    self.assertLessEqual(v-y, 34)

    def test_extended_patch_contains_the_original_and_clears_the_other_candidate(self):
        for seed in (0, 1, 179, 2415, 2659, 2749, 2**256-1):
            original = Polygon(_patch(seed, False))
            extended = Polygon(_patch(seed, True))
            self.assertTrue(original.is_valid and extended.is_valid)
            self.assertTrue(extended.covers(original))
            self.assertTrue(extended.covers(box(-19.5, 15, 19.5, 31)))
            self.assertGreater(extended.distance(scale(original, xfact=-1, origin=(0, 0))), 2)

    def test_invalid_inputs_and_existing_outputs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for args in (("other", "right", False), ("island", "upper", False), ("island", "left", 0)):
                with self.assertRaises(ValueError):
                    render(root, 1, *args)
            self.assertFalse(list(root.iterdir()))
            existing = root / "neutral.pdf"
            existing.write_bytes(b"prior edition")
            with self.assertRaises(ValueError):
                render(root, 1, "island", "left", False)
            self.assertEqual(existing.read_bytes(), b"prior edition")
