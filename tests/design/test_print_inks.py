"""A3 print palette invariants, before any rendering."""
from math import dist
from unittest import TestCase

from chart_chandler.data.atlas import PROFILES
from chart_chandler.design.print_inks import palette
from chart_chandler.design.registry import _lab


class PrintInkTests(TestCase):
    def test_family_roles_and_isolation(self):
        for name, standard in PROFILES.items():
            with self.subTest(profile=name):
                colors = palette(name)
                self.assertEqual(colors.keys(), standard.keys())
                for role, color in colors.items():
                    self.assertRegex(color, r"^#[0-9A-F]{6}$")
                    if role != "road":
                        self.assertNotEqual(color, standard[role])
                self.assertEqual(all(len(set(bytes.fromhex(c[1:]))) == 1 for c in colors.values()),
                                 name == "atlas-ink-v1")
                colors["paper"] = "#000000"
                self.assertNotEqual(palette(name), colors)
        for invalid in (None, {}, "atlas-ink-v2"):
            with self.assertRaises(ValueError):
                palette(invalid)

    def test_separation_for_trail_reading_and_woodland_edges(self):
        for name in PROFILES:
            with self.subTest(profile=name):
                lab = {k: _lab(color) for k, color in palette(name).items()}
                self.assertGreater(lab["land"][0] - lab["route"][0], 55)
                self.assertGreater(lab["paper"][0] - lab["ink"][0], 75)
                self.assertGreater(dist(lab["stream"], lab["route"]), 20)
                self.assertGreater(abs(lab["water"][0] - lab["woodland"][0]), 10)
                self.assertGreater(dist(lab["woodland"], lab["land"]),
                                   30 if name == "atlas-heath-v1" else 10)
