"""A6 controls for visual convergence. Positions are already normalized."""
from copy import deepcopy
from itertools import permutations
import json
from unittest import TestCase

from chart_chandler.evaluate.diversity import summarize


def candidate(name):
    page = dict(frame=[.1, .1, .9, .8], shape="circle",
                labels={"west": [.25, .2], "east": [.8, .85]},
                symbols={"west": [.25, .25], "east": [.8, .8]})
    return dict(id=name, task="locate", geography="f"*64, hashes=[name*64],
                palette={"water": "#0000ff", "paper": "#ffffff"}, pages=[page])


def compare(changed):
    group, = summarize([candidate("a"), changed])["groups"]
    pair, = group["pairs"]
    return pair


class VisualConvergenceTests(TestCase):
    def test_exact_groups_use_every_sheet_in_order(self):
        a = candidate("a")
        a["hashes"].append("b"*64)
        a["pages"].append(deepcopy(a["pages"][0]))
        b, c = (dict(deepcopy(a), id=k) for k in "bc")
        c["hashes"].reverse()
        group, = summarize([b, c, a])["groups"]
        self.assertEqual(group["exact_groups"], [["a", "b"], ["c"]])
        self.assertEqual(group["clusters"], [["a", "b", "c"]])
        self.assertEqual(group["effective_designs"], 1)
        self.assertEqual(group["close_neighbors"], 3)
        self.assertEqual([(p["left"], p["right"], p["exact"]) for p in group["pairs"]],
                         [("a", "b", True), ("a", "c", False), ("b", "c", False)])
        for pair in group["pairs"]:
            self.assertTrue(pair["close"])
            self.assertTrue(all(pair[k] == 0 for k in ("palette", "labels", "symbols", "frame")))

    def test_role_distances_straddle_the_ciede2000_boundary(self):
        # D65 sRGB. Both alterations exceed 6 in CIE76. Only the second exceeds 2 in CIEDE2000.
        for water, expected, close in [("#001cff", 1.9720535, True), ("#001eff", 2.1990844, False)]:
            with self.subTest(water=water):
                b = candidate("b")
                b["palette"]["water"] = water
                pair = compare(b)
                self.assertAlmostEqual(pair["roles"]["water"], expected, places=6)
                self.assertEqual(pair["roles"]["paper"], 0)
                self.assertEqual(pair["palette"], pair["roles"]["water"])
                self.assertEqual(pair["close"], close)

    def test_frame_translation_counts_once_and_resize_counts_far_corner(self):
        b = candidate("b")
        for frame in ([.1, .25, .9, .95], [.1, .1, .9, .65]):
            with self.subTest(frame=frame):
                b["pages"][0]["frame"] = frame
                pair = compare(b)
                self.assertAlmostEqual(pair["frame"], .15)
                self.assertEqual((pair["labels"], pair["symbols"]), (0, 0))
                self.assertFalse(pair["close"])

    def test_euclidean_thresholds_are_inclusive_and_not_rounded(self):
        for kind, dx, dy in [("labels", .006, .008), ("symbols", .003, .004)]:
            for epsilon in (0, .000001):
                with self.subTest(kind=kind, epsilon=epsilon):
                    b = candidate("b")
                    xy = b["pages"][0][kind]["west"]
                    xy[0] += dx
                    xy[1] += dy + epsilon
                    pair = compare(b)
                    self.assertEqual(pair["close"], epsilon == 0)
                    self.assertAlmostEqual(pair[kind], (dx**2 + (dy + epsilon)**2)**.5)
                    marks = pair["pages"][0][kind]
                    self.assertEqual(marks["west"], pair[kind])
                    self.assertEqual(marks["east"], 0)

    def test_worst_displacement_on_later_sheet_is_retained(self):
        a = candidate("a")
        a["hashes"].append("b"*64)
        a["pages"].append(deepcopy(a["pages"][0]))
        b = dict(deepcopy(a), id="b", hashes=["a"*64, "c"*64])
        b["pages"][1]["symbols"]["east"][1] += .006
        group, = summarize([a, b])["groups"]
        pair, = group["pairs"]
        self.assertFalse(pair["exact"])
        self.assertFalse(pair["close"])
        self.assertEqual((group["close_neighbors"], group["effective_designs"]), (0, 2))
        self.assertEqual(pair["pages"][0]["symbols"]["east"], 0)
        self.assertAlmostEqual(pair["pages"][1]["symbols"]["east"], .006)
        self.assertAlmostEqual(pair["symbols"], .006)

    def test_shape_and_correspondence_matter_even_if_positions_match_as_sets(self):
        b = candidate("b")
        b["pages"][0]["shape"] = "diamond"
        pair = compare(b)
        self.assertTrue(pair["shape_changed"])
        self.assertFalse(pair["close"])
        for kind in ("symbols", "labels"):
            b = candidate("b")
            marks = b["pages"][0][kind]
            marks["west"], marks["east"] = marks["east"], marks["west"]
            pair = compare(b)
            self.assertGreater(pair[kind], .7)
            self.assertFalse(pair["close"])

    def test_missing_features_role_or_sheet_cannot_create_a_close_pair(self):
        for kind in ("symbols", "labels", "palette", "pages"):
            with self.subTest(kind=kind):
                b = candidate("b")
                if kind == "palette":
                    del b["palette"]["water"]
                    missing = "right.palette.water"
                elif kind == "pages":
                    b["pages"].append(deepcopy(b["pages"][0]))
                    b["hashes"].append("c"*64)
                    missing = "left.pages.2"
                else:
                    del b["pages"][0][kind]["east"]
                    missing = f"right.pages.1.{kind}.east"
                pair = compare(b)
                self.assertFalse(pair["close"])
                self.assertEqual(pair["missing"], [missing])

    def test_task_and_geography_partition_even_identical_rasters(self):
        a = candidate("a")
        inputs = [a, dict(a, id="b", task="compare"), dict(a, id="c", geography="e"*64)]
        groups = summarize(inputs)["groups"]
        self.assertCountEqual([(g["task"], g["geography"]) for g in groups],
                              [(r["task"], r["geography"]) for r in inputs])
        for group in groups:
            self.assertFalse(group["pairs"])
            self.assertEqual((group["close_neighbors"], group["effective_designs"]), (0, 1))

    def test_close_neighbors_do_not_chain_and_replay_is_byte_stable(self):
        # Exact binary offsets. A–B and B–C tie, yet A–C exceeds the label limit.
        rows = [candidate(k) for k in "abcd"]
        rows[1]["pages"][0]["labels"]["west"][0] += 1/128
        rows[2]["pages"][0]["labels"]["west"][0] += 2/128
        rows[3]["pages"][0]["frame"] = [.1, .25, .9, .95]
        before = deepcopy(rows)
        report = summarize(rows)
        group, = report["groups"]
        self.assertEqual(len(group["pairs"]), 6)
        close = {(p["left"], p["right"]): p["labels"] for p in group["pairs"] if p["close"]}
        self.assertEqual(close, {("a", "b"): 1/128, ("b", "c"): 1/128})
        self.assertEqual(group["close_neighbors"], 3)
        self.assertEqual(group["effective_designs"], 3)
        self.assertEqual(group["clusters"], [["a", "b"], ["c"], ["d"]])
        for order in permutations(rows):
            self.assertEqual(json.dumps(summarize(list(order)), allow_nan=False), json.dumps(report))
        self.assertEqual(rows, before)
        self.assertNotIn("accepted", report)
        self.assertNotIn("verdict", report)

    def test_ambiguous_identity_invalid_geometry_and_incomplete_hashes_are_rejected(self):
        a = candidate("a")
        for b in (candidate("a"), dict(candidate("b"), hashes=[]), dict(candidate("b"), geography="")):
            with self.assertRaises(ValueError):
                summarize([a, b])
        for x in (float("nan"), float("inf"), True, -.01, 1.01):
            b = candidate("b")
            b["pages"][0]["labels"]["west"][0] = x
            with self.subTest(x=x), self.assertRaises(ValueError):
                summarize([a, b])
