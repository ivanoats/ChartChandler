"""Producer regressions for the two planned atlas media and label repair."""
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from xml.etree import ElementTree

from chart_chandler.evaluate import pdf
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import draft, read
from chart_chandler.design.atlas import project
from chart_chandler.design.feasibility import enumerate_layouts
from chart_chandler.renderers.atlas import Font, FONT_DIR, Plate, render_atlas


def workshop(slug="juniper-wash", scale=30000):
    result = enumerate_layouts({"source": slug})
    crs, features = project(json.loads(read(slug, ROOT)), result["extent"])
    choice, = [c for c in result["candidates"] if c["family"] == "series" and c["scale"] == scale]
    pages = [dict(p, frame_pt=choice["frame_pt"]) for p in choice["pages"]]
    return dict(crs=crs, features=features, family="series", pages=pages,
                proposal={"label_pt": 14, "hatch": True})


def svg_pages(html):
    payload = re.search(r'<script type="application/json" id="pages">(.*?)</script>', html)[1]
    for page in json.loads(payload):
        yield ElementTree.fromstring("<svg>" + page["svg"] + "</svg>")


@skipUnless((FONT_DIR / "Arial Bold.ttf").is_file(), "macOS atlas typefaces")
class PlannedAtlasTests(TestCase):
    def test_large_names_and_clipped_hatches_in_both_media(self):
        atlas = workshop()
        original = deepcopy(atlas)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for medium in ("web", "print"):
                spec = draft("juniper-wash", medium, "atlas-ink-v1")
                render_atlas(spec, atlas, folder, repair={"placement": "alternates"})
            html = (folder / "index.html").read_text()
            self.assertIn(".stop-label{font-size:14px", html)
            self.assertIn("i.woodland{background:repeating-linear-gradient", html)
            with pdf.open(folder / "atlas.pdf") as doc:
                for page, svg, plan in zip(doc, svg_pages(html), atlas["pages"], strict=True):
                    labels = svg.findall("text")
                    self.assertEqual([n.attrib["data-id"] for n in labels], plan["stops"])
                    self.assertEqual({n.attrib["font-size"] for n in labels}, {"14"})
                    spans = [s for b in page.get_text("dict", flags=pdf.TEXT_PRESERVE_SPANS)["blocks"]
                             for line in b["lines"] for s in line["spans"] if 92 < s["origin"][1] < 560]
                    self.assertEqual({s["size"] for s in spans}, {14})
                    self.assertCountEqual([s["text"] for s in spans], [n.text for n in labels])

                    def points(node):
                        return [tuple(map(float, pair.split(","))) for pair in node.attrib["points"].split()]

                    woods = unary_union([Polygon(points(p)) for p in svg.findall(".//*[@class='woodland']")])
                    hatches = svg.findall(".//*[@class='woodland-hatch']")
                    self.assertGreater(len(hatches), 0)
                    for segment in hatches:
                        self.assertTrue(woods.buffer(.002).covers(LineString(points(segment))))
                    printed = [d for d in page.get_drawings() if d["stroke_opacity"]
                               and abs(d["width"]-.35) < .001 and 92 <= d["rect"].y0 < 560]
                    self.assertEqual(len(printed), len(hatches))
        self.assertEqual(atlas, original)

    def test_repair_changes_placement_without_shrinking_or_dropping_names(self):
        font = Font(fontfile=str(FONT_DIR / "Arial Bold.ttf"))
        for slug, scale, repair in (("juniper-wash", 30000, "alternates"),
                                    ("copper-vale", 20000, "leaders")):
            atlas = workshop(slug, scale)
            for size in (11, 14):
                treatment = dict(atlas, proposal={"label_pt": size, "hatch": False})
                with self.subTest(slug=slug, size=size), TemporaryDirectory() as tmp:
                    spec = draft(slug, "web")
                    folder = Path(tmp)
                    render_atlas(spec, treatment, folder)
                    before = (folder / "index.html").read_text()
                    self.assertNotIn("woodland-hatch", before)
                    render_atlas(spec, treatment, folder, repair={"placement": repair})
                    after = (folder / "index.html").read_text()
                    self.assertNotEqual(before, after)
                    for a, b, page in zip(svg_pages(before), svg_pages(after), atlas["pages"], strict=True):
                        for svg in (a, b):
                            self.assertEqual([n.attrib["data-id"] for n in svg.findall("text")], page["stops"])
                            self.assertEqual({n.attrib["font-size"] for n in svg.findall("text")}, {str(size)})
                        plate = Plate(atlas["features"], page, font, repair, size=size)
                        for left, right in combinations(plate.labels.values(), 2):
                            self.assertFalse(left.conflicts(right))
                        for name in plate.stops:
                            label = plate.labels[name["id"]]
                            self.assertEqual(label.width, font.text_length(name["name"], fontsize=size))

    def test_unsupported_treatment_fails_before_drawing(self):
        atlas = workshop()
        spec = draft("juniper-wash", "print")
        for proposal in (None, {}, {"label_pt": 10, "hatch": True}, {"label_pt": 11, "hatch": 1}):
            with self.subTest(proposal=proposal), TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError):
                    render_atlas(spec, dict(atlas, proposal=proposal), Path(tmp))
                self.assertFalse(list(Path(tmp).iterdir()))
