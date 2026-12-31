"""A6 mutation checks for measured editions and the separate teaching roster."""
from copy import deepcopy
import json
from types import SimpleNamespace
from unittest import TestCase, skipUnless

from shapely.geometry import LineString, box

from chart_chandler.contracts import ROOT, canonical
from chart_chandler.evaluate import atlas, editions, pilot_oracle
from chart_chandler.pdf_support import Point, Rect


class PaintedEdition(TestCase):
    """Mutate the decoded marks in isolation, without asking a renderer for expectations."""

    def setUp(self):
        self.palette = dict(ink="#000000", paper="#ffffff", route="#ff0000")
        ink, paper, route = (0, 0, 0), (1, 1, 1), (1, 0, 0)
        self.spans = [dict(text="Test", origin=(20, 77), font="Georgia-Italic"),
                      dict(text="Oak", origin=(20, 150), font="TimesNewRomanPS-BoldMT")]
        self.marks = []
        for y in (120, 343):
            for width, color in [(5.5, paper), (2.5, route), (.55, paper)]:
                self.marks.append(dict(rect=Rect(20, y, 33, y), items=[("l", Point(20, y), Point(33, y))],
                                       stroke_opacity=1, width=width, color=color,
                                       dash=([2, 2.5], 0) if width == .55 else None))
            for radius, fill in [(4, ink), (1.6, paper)]:
                self.marks.append(dict(rect=Rect(64-radius, y-radius, 64+radius, y+radius),
                                       items=[("c",)], fill=fill, fill_opacity=1))

    def check(self, marks, spans):
        page = SimpleNamespace(marks=SimpleNamespace(spans=spans), get_drawings=lambda: marks)
        return editions.check(page, "classic", "Test", 300, 20, self.palette)

    def test_wrong_type_casing_paint_order_symbol_and_key_rejected(self):
        self.check(self.marks, self.spans)
        for index in range(2):
            spans = deepcopy(self.spans)
            spans[index]["font"] = "Arial-BoldMT"
            with self.assertRaisesRegex(ValueError, "type"):
                self.check(self.marks, spans)
        for index, attrs in [(0, {"width": 5}), (1, {"stroke_opacity": .5}), (2, {"dash": None}),
                             (3, {"fill_opacity": .5}), (4, {"rect": Rect(63, 119, 65, 121)}),
                             (7, {"dash": ([2, 2.5], .5)}), (9, {"rect": Rect(63.4, 341.4, 66.6, 344.6)})]:
            marks = deepcopy(self.marks)
            marks[index].update(attrs)
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.check(marks, self.spans)
        with self.assertRaises(ValueError):
            self.check(self.marks[1:2] + self.marks[:1] + self.marks[2:], self.spans)
        with self.assertRaises(ValueError):
            self.check(self.marks[:-1], self.spans)

    def test_dash_phase_follows_whole_route_across_sheet_boundary(self):
        control = dict(request=dict(answers=dict(edition="classic")), full_route=LineString([(-7, 28), (40, 28)]))
        sheet = dict(edition=self.check(self.marks, self.spans))
        with self.assertRaisesRegex(ValueError, "phase"):
            editions.check_registration(sheet, control)
        self.marks[2]["dash"] = ([2, 2.5], 2.5)
        editions.check_registration(dict(edition=self.check(self.marks, self.spans)), control)

    def test_woodland_requires_chevron_pairs_and_legend(self):
        def chevrons(y):
            upper, lower = Point(20, y-2), Point(20, y-.5)
            return [[("l", Point(18.5, y), upper), ("l", upper, Point(21.5, y))],
                    [("l", Point(18, y+2), lower), ("l", lower, Point(22, y+2))]]
        marks = chevrons(110) + chevrons(342.5)
        self.assertEqual(editions._trees(marks, 300, 10), [(10, 18)])
        for changed in [marks[:2], marks[1:], marks + marks[:1]]:
            with self.assertRaises(ValueError):
                editions._trees(changed, 300, 10)

    def test_woodland_grid_accounts_for_overlapping_polygons(self):
        control = dict(request=dict(answers=dict(edition="alpine")), grid=(5, 5), frame=(0, 0, 25, 10),
                       objects={"a": ("woodland", box(0, 0, 25, 10)), "b": ("woodland", box(0, 0, 10, 10))})
        marks = [(5, 5), (5, 5), (20, 5)]
        editions.check_registration(dict(edition=dict(trees=marks)), control)
        for changed in [marks[1:], marks[:-1], marks + [(20, 5)], marks[:2] + [(20.1, 5)]]:
            with self.assertRaises(ValueError):
                editions.check_registration(dict(edition=dict(trees=changed)), control)


PRACTICE = ROOT / "fixtures/oracles/s13-practice.json"


@skipUnless(PRACTICE.is_file(), "Private practice roster")
class PracticeExamples(TestCase):
    def test_examples_are_separate_and_the_intake_excludes_the_answer(self):
        examples = pilot_oracle.practice_cases()
        self.assertEqual(len(examples), 4)
        self.assertEqual({t["family"] for t in examples}, {"sequence", "orientation", "distance", "proximity"})
        self.assertTrue(set(atlas.PRACTICE_PINS).isdisjoint(atlas.PILOT_PINS))
        for task in examples:
            request = task["requirements"]
            answer = task["choices"][task["correct"]]
            self.assertIn(answer, task["rationale"])
            for text in (task["question"], task["rationale"], answer):
                self.assertNotIn(text.encode(), canonical(request))

    def test_wrong_answer_or_reused_geography_is_rejected(self):
        items = json.loads(PRACTICE.read_bytes())
        for i in range(4):
            wrong = deepcopy(items)
            wrong[i]["correct"] = (wrong[i]["correct"] + 1) % 4
            with self.assertRaisesRegex(ValueError, "Wrong pilot key"):
                pilot_oracle._practice(wrong)
        items[0]["source"] = items[1]["source"]
        with self.assertRaisesRegex(ValueError, "separate geography"):
            pilot_oracle._practice(items)
