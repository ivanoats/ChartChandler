"""A6 mutation tests against independent samples in physical page points."""
from copy import deepcopy
from unittest import TestCase

from chart_chandler.evaluate import compositions as checks
from chart_chandler.pdf_support import Point, Rect


INK = (0, 0, 0)
PAPER = (1, 1, 1)
BLUE = (0, 0, 1)
PALETTE = dict(ink="#000000", paper="#ffffff", stream="#0000ff", water="#00ffff")


def stroke(items, color, weight, *, fill=None, bounds=None):
    return dict(items=items, rect=bounds, color=color, width=weight, stroke_opacity=1,
                fill=fill, fill_opacity=int(fill is not None), dash=None)


class CompositionControls(TestCase):
    def test_wrong_order_or_multiple_endpoint_pairs(self):
        checks.endpoints(["Birch", "Birch to Ash", "Map"], "Birch", "Ash")
        for altered in ([], ["Ash to Birch"], ["Birch to Ash", "Birch to Ash"], ["Birch to Alder"]):
            with self.assertRaisesRegex(ValueError, "endpoints"):
                checks.endpoints(altered, "Birch", "Ash")

    def test_mismatched_units_or_missing_ruler_segments_fail(self):
        frame = Rect(63, 128, 405, 596)
        bar = stroke([("l",)], INK, 2, bounds=Rect(63, 82, 153, 82))
        cells = [stroke([("re",)], INK, .45, fill=INK if x != 189 else None, bounds=Rect(x, y, x+90, y+2))
                 for y in (124, 598) for x in (99, 189, 279)]
        controls = [bar, *cells]
        checks._rulers(controls, PALETTE, frame, 82)
        for i, change in [(0, dict(rect=Rect(63, 82, 153.05, 82))),
                          (1, dict(rect=Rect(99, 124, 188, 126))),
                          (5, dict(fill=INK, fill_opacity=1)), (6, dict(stroke_opacity=.2))]:
            altered = deepcopy(controls)
            altered[i].update(change)
            with self.subTest(index=i), self.assertRaises(ValueError):
                checks._rulers(altered, PALETTE, frame, 82)
        with self.assertRaises(ValueError):
            checks._rulers(controls[:-1], PALETTE, frame, 82)

    def test_only_visible_shorelines_get_exact_casings(self):
        frame = Rect(63, 56, 405, 524)
        a, b, c, d = Point(63, 201), Point(405, 231), Point(405, 281), Point(63, 225)
        bank1, clip, bank2 = ("l", a, b), ("l", b, c), ("l", c, d)
        water = dict(items=[bank1, clip, bank2], fill=(0, 1, 1), color=None, fill_opacity=1)

        def bank(segment):
            return [stroke([segment], PAPER, 2.8), stroke([segment], BLUE, .8)]

        controls = [water, *bank(bank1), *bank(bank2)]
        checks._shores(controls, PALETTE, frame)
        for altered in (controls[:3], controls + bank(clip), controls + bank(bank2),
                        controls[:-1], controls[:2] + controls[3:], [water, *bank(bank2), *bank(bank2)],
                        [water, *bank(bank1), *bank(("l", c, Point(63, 226)))],
                        [water, *bank(bank1), *reversed(bank(bank2))]):
            with self.assertRaises(ValueError):
                checks._shores(altered, PALETTE, frame)

    def test_removing_or_repainting_stream_casing_fails(self):
        items = [("l", Point(50, 177), Point(60, 182))]
        casing, water = stroke(items, PAPER, 2.15), stroke(items, BLUE, 1.1)
        checks._casing([casing, water], PALETTE, "stream", 1.1, "paper", 2.15)
        for altered in ([water], [water, casing], [dict(casing, color=INK), water],
                        [casing, dict(water, stroke_opacity=.1)], [casing, dict(water, dash=([1, 2], 0))]):
            with self.assertRaises(ValueError):
                checks._casing(altered, PALETTE, "stream", 1.1, "paper", 2.15)
