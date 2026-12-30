import re
import unittest

from chart_chandler.intake.review import html


def sample():
    answers = dict(purpose="Find a place to pause and compare the stream with the trail.",
                   needs=["water", "paper", "offline"], audience="Family walking groups",
                   page_budget=3, geography={"source": "juniper-wash"})
    pages = [dict(extent=[1000 + x, 500, 2900 + x, 3100], scale=20000, stops=[])
             for x in (0, 1520, 3040)]
    design = dict(pages=pages, target_path=[[1200, 900], [5500, 2450]], scale=20000, frame_pt=[342, 468], family="series",
                  page_count=3, medium="print", crs="EPSG:32626", extent=[-29, 45, -28, 46],
                  profile_id="atlas-survey-v1", palette={"water": "#A6D8E0", "route": "#B5361D"},
                  label_pt=11, hierarchy=["Keep the trail in front of the terrain."],
                  reasons=["Three sheets cover the entire route."])
    return dict(version="proposal-1", status="proposed", answers=answers, design=design,
                questions=[], next_steps=["Review the coverage."],
                alternatives=[dict(scale=40000, frame_pt=[540, 342], page_count=1, family="overview")])


class ReviewTests(unittest.TestCase):
    def test_layout_and_alternatives(self):
        page = html(sample())
        self.assertEqual(page, html(sample()))
        for text in ["Juniper Wash", "Family walking groups", "water, paper, offline",
                     "1:20,000", "1:40,000", "Review the coverage.", "4.75 × 6.5 in",
                     "Three sheets cover", "Keep the trail", "For review only", "#A6D8E0"]:
            self.assertIn(text, page)
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r"(?i)<script|\bsrc=|https?://|<form")
        self.assertIn("<polyline points=", page)
        boxes = re.findall(r'<rect x="([-.\d]+)" y="([-.\d]+)" width="([.\d]+)" '
                           r'height="([.\d]+)" fill="#55877c"', page)
        self.assertEqual(len(boxes), 3)
        x, y, width, height = map(float, boxes[0])
        self.assertAlmostEqual(width / height, 1900/2600, places=5)
        self.assertAlmostEqual((float(boxes[1][0]) - x) / width, .8, places=5)
        self.assertAlmostEqual(float(boxes[1][1]), y)

    def test_questions_without_design(self):
        for status in ("needs_input", "blocked"):
            page = html(dict(status=status, design=None, answers=42, questions=["<budget?>"],
                             next_steps=["Revise & retry."]))
            self.assertIn("&lt;budget?&gt;", page)
            self.assertIn("Revise &amp; retry.", page)
            self.assertNotIn("Proposed layout", page)

    def test_untrusted_copy_and_style(self):
        result = sample()
        result["answers"]["purpose"] = '</p><script>alert("x")</script>'
        result["design"]["hierarchy"] = ["<img>"]
        page = html(result)
        self.assertNotIn("<script", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("&lt;img&gt;", page)
        result["design"]["palette"]["water"] = "#ffffff;position:fixed"
        with self.assertRaises(ValueError):
            html(result)
