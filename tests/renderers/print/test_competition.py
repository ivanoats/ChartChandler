"""Printer checks for the fixed-legend competition experiment."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.competition import render_pair


def print_guides(seed, kind):
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        render_pair(folder, seed, kind)
        return {p.stem: p.read_bytes() for p in folder.iterdir()}


class CompetitionTests(TestCase):
    def test_same_control_supports_both_treatments_at_each_leg_and_spacing(self):
        legends = set()
        images = set()
        for seed in range(8):
            road = print_guides(seed, "road")
            stream = print_guides(seed, "stream")
            self.assertEqual(set(road), {"clean", "altered"})
            self.assertEqual(road["clean"], stream["clean"])
            for pdf in (road["clean"], road["altered"], stream["altered"]):
                image = raster(pdf, 0, 72)
                legends.add(image.crop((0, 393, 620, 449)).tobytes())
                images.add(image.crop((30, 78, 590, 388)).tobytes())
        self.assertEqual(len(legends), 1)
        self.assertEqual(len(images), 24)

    def test_deterministic_and_refuses_reused_destination_or_unknown_layer(self):
        original = print_guides(19, "stream")
        # Interleave a different landscape to catch leaked state across jobs.
        self.assertNotEqual(original["clean"], print_guides(20, "stream")["clean"])
        self.assertEqual(print_guides(19, "stream"), original)
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            with self.assertRaises(ValueError):
                render_pair(folder, 1, "rail")
            self.assertEqual(list(folder.iterdir()), [])
            existing = folder / "clean.pdf"
            existing.write_bytes(b"preserve")
            with self.assertRaises(ValueError):
                render_pair(folder, 1, "road")
            self.assertEqual(existing.read_bytes(), b"preserve")
            self.assertFalse((folder / "altered.pdf").exists())
