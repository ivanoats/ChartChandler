"""Guide templates, immutable fixture policy and sibling design contracts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import LineString

from chart_chandler.contracts import ROOT
from chart_chandler.data import snapshot
from chart_chandler.data.guide import unpack
from chart_chandler.design.guide import build_guide, spread
from chart_chandler.renderers.guide import web_guide
from chart_chandler.workflow import design, source


def draft(medium):
    return json.loads((ROOT / f"examples/larchwater-{medium}.json").read_bytes())


class GuideDesign(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name)

    def test_separate_jobs_share_one_plan(self):
        plans = []
        for medium in ("print", "web"):
            spec = draft(medium)
            inputs, output = self.path / medium, self.path / (medium + "-design")
            inputs.mkdir()
            output.mkdir()
            source(spec, {}, inputs)
            design(spec, {"source":inputs}, output)
            plans.append((output / "guide.json").read_bytes())
            choices = json.loads((output / "design.json").read_bytes())
            self.assertEqual(choices["hierarchy"][:2], ["route", "stops"])
        self.assertEqual(*plans)

    def test_another_extent_and_scale(self):
        brief = dict(extent=[0,0,6000,6000], seam_x=3000, south_y=500, scale=20000, frame_in=[4,6])
        route = LineString([(1200,800),(2400,2000),(3600,2000),(4700,3250)])
        frames, d = spread(brief, route)
        self.assertEqual(frames["west"], [968,500,3000,3548])
        self.assertEqual(frames["east"], [3000,500,5032,3548])
        self.assertEqual(route.interpolate(d).x,3000)
        for other in [route.reverse(), LineString([(0,0),(3000,1500)]),
                      LineString([(1200,750),(3400,1100),(2700,1900),(4000,2200)])]:
            with self.assertRaises(ValueError):
                spread(brief, other)

    def test_editorial_changes_dont_move_the_route(self):
        source(draft("print"), {}, self.path)
        path = self.path/"brief.json"
        brief = json.loads(path.read_bytes())
        first = build_guide("First edition", self.path)
        brief["stops"][1][2] = "New note."
        path.write_text(json.dumps(brief))
        second = build_guide("Second edition", self.path)
        self.assertEqual(first["profile"],second["profile"])
        self.assertEqual(second["stops"][1]["note"],"New note.")
        brief["stops"].reverse()
        path.write_text(json.dumps(brief))
        with self.assertRaises(ValueError):
            build_guide("Wrong direction", self.path)

    def test_unregistered_changes_rejected(self):
        spec = draft("print")
        for key, value in [("synthetic",False), ("title","Other"),
                           ("limits",dict(spec["limits"], max_cost_usd=1)),
                           ("sources",[dict(spec["sources"][0], uri="file:///tmp/foo")])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                snapshot(dict(spec, **{key:value}))
        with self.assertRaises(ValueError):
            unpack(b"unknown", self.path)
        self.assertFalse(list(self.path.iterdir()))

    def test_payload_cannot_terminate_script(self):
        data = {"title":"</script><script>alert(1)</script>"}
        web_guide(data,self.path)
        html = (self.path / "index.html").read_text()
        self.assertNotIn(data["title"],html)
        payload = html.split('type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(payload),data)
