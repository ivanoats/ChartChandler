"""Check the printer's isolation and reproducibility on synthetic practice inputs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.renderers.print.visual_challenge import render_pair


def _print(seed, kind):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        render_pair(folder, seed, kind)
        return {path.name: path.read_bytes() for path in folder.iterdir()}


class VisualChallengeTests(TestCase):
    def test_seeds_define_landscapes_independently_of_treatment(self):
        first = _print(264, "association")
        second = _print(264, "hierarchy")
        self.assertEqual(set(first), {"clean.pdf", "altered.pdf"})
        self.assertEqual(first["clean.pdf"], second["clean.pdf"])
        self.assertEqual(len({*first.values(), *second.values()}), 3)
        self.assertNotEqual(first["clean.pdf"], _print(485, "association")["clean.pdf"])
        self.assertEqual(first, _print(264, "association"))
        self.assertEqual(second, _print(264, "hierarchy"))

    def test_refuses_unrecognized_changes_and_existing_outputs(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                render_pair(folder, 1, "road")
            self.assertEqual(list(folder.iterdir()), [])
            previous = folder / "clean.pdf"
            previous.write_bytes(b"preserve")
            with self.assertRaises(ValueError):
                render_pair(folder, 1, "association")
            self.assertEqual(previous.read_bytes(), b"preserve")
            self.assertFalse((folder / "altered.pdf").exists())
