"""Rehearse independent, repeatable rendering of all six judgment slots."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.judgment import render_pair


def _print(seed, kind):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        render_pair(root, seed, kind)
        return {path.stem: path.read_bytes() for path in root.iterdir()}


class JudgmentPrint(TestCase):
    def test_every_family_has_one_key_and_distinct_treatments_on_either_side(self):
        maps, legends = set(), set()
        for slot in range(6):
            association = _print(slot, "association")
            contrast = _print(slot, "contrast")
            self.assertEqual(set(association), {"clean", "altered"})
            self.assertEqual(association["clean"], contrast["clean"])
            for pdf in (association["clean"], association["altered"], contrast["altered"]):
                image = raster(pdf, 0, 144)
                self.assertEqual(image.size, (1240, 880))
                maps.add(image.crop((52, 140, 1188, 748)).tobytes())
                legends.add(image.crop((0, 756, 1240, 880)).tobytes())
        self.assertEqual(len(maps), 18)
        self.assertEqual(len(legends), 3)

    def test_repeat_after_other_families_and_vary_within_each_family(self):
        originals = [_print(seed, "association") for seed in range(3)]
        for seed, original in enumerate(originals):
            other = _print(seed+6, "association")
            self.assertNotEqual(original["clean"], other["clean"])
            self.assertEqual(_print(seed, "association"), original)

    def test_reject_unknown_change_and_preserve_previous_work(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                render_pair(root, 42, "missing")
            self.assertFalse(list(root.iterdir()))
            existing = root / "altered.pdf"
            existing.write_bytes(b"previous draft")
            with self.assertRaises(ValueError):
                render_pair(root, 42, "contrast")
            self.assertEqual(existing.read_bytes(), b"previous draft")
            self.assertFalse((root / "clean.pdf").exists())
