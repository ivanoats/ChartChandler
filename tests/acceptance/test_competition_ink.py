"""Verify control, movement and ink constraints independently of intended placements."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import FloatObject
from shapely import LineString, Point

from chart_chandler.evaluate.competition_ink import (
    Plate, _movement, _spacing, _visible_competition, detect, measure, names, verify,
)
from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.competition import render_pair


def _pair(seed, kind):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        render_pair(root, seed, kind)
        return [(root / f"{name}.pdf").read_bytes() for name in ("clean", "altered")]


def _edit(raw, operator, old, new, last=False):
    writer = PdfWriter(clone_from=BytesIO(raw))
    page = writer.pages[0]
    content = page.get_contents()
    ops = content.operations
    matches = [i for i, (args, op) in enumerate(ops) if op == operator and args == old]
    ops[matches[-1 if last else 0]] = ([FloatObject(n) for n in new], operator)
    content.operations = ops
    page.replace_contents(content)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class CompetitionInk(TestCase):
    def test_printer_pairs_locate_the_left_endpoint_in_both_layers(self):
        for index in range(8):
            kind = "road" if index < 4 else "stream"
            with self.subTest(index=index):
                clean, altered = _pair(index, kind)
                target = names(clean)[index % 4]
                self.assertEqual(detect(clean), [])
                self.assertEqual(detect(altered), [(target, kind)])
                self.assertEqual(verify(clean, altered, kind), target)
                result = measure(altered)
                self.assertEqual(result["leg"], index % 4)
                self.assertEqual(result["spacing"], "wider" if index < 4 else "closer")
                self.assertEqual(result["run"] >= 57, index >= 4)
                self.assertEqual(result["gap"] < 5.4, index >= 4)

    def test_reject_unknown_or_contradictory_spacing(self):
        for gap, run in ((4.9, 56), (5.8, 57), (5.3, 50), (5.8, 39), (4.9, 80)):
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                _spacing(gap, run)
        with self.assertRaisesRegex(ValueError, "one crowded leg"):
            measure(_pair(0, "stream")[0])

    def test_sustained_parallel_paths_not_isolated_crossings(self):
        samples = [Point(i, 0) for i in range(101)]

        def check(*paths):
            return Plate(["A", "B"], {"A": samples}, {"road": paths}).findings()

        first = LineString([(0, 5), (100, 5)])
        crossing = LineString([(30, -30), (30, 30)])
        clear = LineString([(0, 12), (100, 12)])
        near = LineString([(0, 11), (100, 11)])
        self.assertEqual(check(first, clear), [])
        self.assertEqual(check(crossing, clear), [])
        self.assertEqual(check(first, near), [("A", "road")])
        with self.assertRaisesRegex(ValueError, "Indeterminate"):
            check(first, crossing)
        with self.assertRaisesRegex(ValueError, "Multiple"):
            Plate(["A", "B", "C"], {"A": samples, "B": samples}, {"road": [first, near]}).findings()

    def test_bad_twins_and_unknown_layers(self):
        clean, altered = _pair(3, "road")
        for a, b, role in ((clean, altered, "route"), (clean, altered, "stream"), (clean, clean, "road"),
                           (altered, clean, "road"), (clean, b"truncated", "road"),
                           (clean, _pair(7, "road")[1], "road")):
            with self.assertRaises(ValueError):
                verify(a, b, role)

    def test_missing_or_duplicated_walking_route_with_unchanged_swatch(self):
        clean, altered = _pair(1, "road")
        writer = PdfWriter(clone_from=BytesIO(altered))
        page = writer.pages[0]
        content = page.get_contents()
        ops = content.operations
        start = ops.index(([.75, .17, .13], b"RG"))
        end = ops.index(([], b"S"), start) + 1
        for count in (0, 2):
            content.operations = ops[:start] + ops[start:end] * count + ops[end:]
            page.replace_contents(content)
            output = BytesIO()
            writer.write(output)
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "Expected exactly one walking route"):
                verify(clean, output.getvalue(), "road")

    def test_other_network_must_be_unchanged(self):
        clean, altered = _pair(1, "road")
        page = PdfWriter(clone_from=BytesIO(altered)).pages[0]
        ops = page.get_contents().operations
        start = ops.index(([.12, .46, .68], b"RG"))
        positions = [args for args, op in ops[start:] if op == b"l"]
        x, y = positions[0]
        with self.assertRaisesRegex(ValueError, "Other network changed"):
            verify(clean, _edit(altered, b"l", positions[0], [x, y + .05]), "road")

    def test_fixed_walk_and_legend_cannot_be_restyled_in_either_twin(self):
        clean, altered = _pair(4, "stream")
        for last in (False, True):
            a, b = (_edit(doc, b"w", [1.9], [1.7], last) for doc in (clean, altered))
            for source in (a, clean):
                with self.assertRaisesRegex(ValueError, "route stroke"):
                    verify(source, b, "stream")
        with self.assertRaisesRegex(ValueError, "legend swatch"):
            verify(clean, _edit(altered, b"m", [30, 35], [31, 35]), "stream")
        with self.assertRaisesRegex(ValueError, "outside path"):
            verify(clean, _edit(altered, b"w", [.6], [.4]), "stream")

    def test_only_two_paths_in_the_selected_leg_can_move(self):
        lines = [LineString([(0, y), (80, y), (120, y)]) for y in (20, 30)]
        new = [LineString([(0, y), (80, y-15), (120, y-5)]) for y in (20, 30)]
        samples = [Point(0, 0), Point(100, 0)]
        with self.assertRaisesRegex(ValueError, "two lines"):
            _movement(lines, [lines[0], new[1]], samples)
        with self.assertRaisesRegex(ValueError, "outside the target leg"):
            _movement(lines, new, samples)

    def test_moved_crossing_paths_cannot_substitute_for_banks(self):
        paths = [LineString([(40, 78), (60, 388)]), LineString([(70, 78), (80, 388)])]
        with self.assertRaisesRegex(ValueError, "west-east banks"):
            _movement(paths, paths[::-1], [Point(30, 10), Point(85, 10)])

    def test_route_and_competitors_must_be_visible(self):
        from PIL import Image
        points = [Point(i + 1, 10) for i in range(101)]
        lines = [LineString([(0, y), (120, y)]) for y in (15, 20)]
        image = Image.new("RGB", (240, 100), "white")
        with self.assertRaisesRegex(ValueError, "missing in rendered ink"):
            _visible_competition(points, lines, image, "stream")

    def test_pixel_change_in_legend_or_map_is_rejected(self):
        clean, altered = _pair(2, "road")
        before, after = [raster(pdf, 0, 144) for pdf in (clean, altered)]
        for pixel, reason in (((84, 828), "Changed legend"), ((300, 350), "outside the target leg"),
                              ((740, 350), "Unexpected pixels")):
            changed = after.copy()
            changed.putpixel(pixel, (0, 0, 0))
            with (
                patch("chart_chandler.evaluate.competition_ink.raster", side_effect=[before, changed, after]),
                self.assertRaisesRegex(ValueError, reason),
            ):
                verify(clean, altered, "road")
