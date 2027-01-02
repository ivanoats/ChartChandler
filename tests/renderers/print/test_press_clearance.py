"""Press lettering should draw exactly the backing and rows scored at placement."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pypdf import PdfReader
from shapely import LineString, MultiLineString, Point, box

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers import atlas
from chart_chandler.renderers.print import network, press


def plan(source, **options):
    request = dict(geography={"source": source}, audience="Walkers", purpose="Trace trail crossings.",
                   medium="print", page_budget=2, needs=["paper", "water"], imprint="neutral",
                   edition="transit", composition="frieze", symbols="diamond", pipeline="press",
                   inks="alternative", preparation="atlas", lettering="classic", rasterizer="pdfium",
                   stream_clearance=True)
    spec = drafts(propose(request | options), version="0.2")[0]
    return spec, plan_for(spec, json.loads(read(source, ROOT)))


class PressClearance(TestCase):
    def test_shore_ink_protects_both_label_forms_and_leader_casing(self):
        path = LineString([(0, 0), (1, 1)])
        lake = box(20, 20, 60, 60)
        for composition, edition, width in (("folio", "transit", .8), ("frieze", "classic", .55),
                                             ("frieze", "field", 0)):
            with self.subTest(composition=composition, edition=edition):
                rim = press.shoreline_width(edition, composition)
                self.assertEqual(rim, width)
                policy = network.NetworkClearance([], (100, 100), path, path, path, lake,
                                                  press=True, shore_width=rim)
                for zone, gap in ((policy.protected, .4), (policy.compact, .4), (policy.leader_shore, 1.325)):
                    edge = 60 + width / 2 + gap
                    self.assertTrue(zone.intersects(Point(edge - .01, 40)))
                    self.assertFalse(zone.intersects(Point(edge + .01, 40)))

    def test_wrapped_names_and_stepped_backings_in_transit_pdf(self):
        spec, data = plan("juniper-wash", road_clearance=True)
        with TemporaryDirectory() as tmp, patch.object(press, "render", wraps=press.render) as draw:
            versions = atlas.render_atlas(spec, data, Path(tmp))
            self.assertEqual((versions["press"], versions["stream_clearance"], versions["road_clearance"]),
                             ("1", "1", "5"))
            plates = draw.call_args.args[2]
            self.assertTrue(any(label.stepped for p in plates for label in p.labels.values()))
            pages = PdfReader(Path(tmp) / "atlas.pdf").pages
            for page, plate in zip(pages, plates, strict=True):
                ops = page.get_contents().get_data().decode("ascii").splitlines()
                names = [bytes.fromhex(op.split("<")[1].split(">")[0]).decode("cp1252")
                         for op in ops if op.startswith("BT /Strong 11 Tf ")]
                expected = []
                streams = MultiLineString([p for k, p in plate.paths if k == "stream"])
                rectangles = []
                for stop in plate.stops:
                    label = plate.labels[stop["id"]]
                    rows = [word for word, _ in label.rows] or [stop["name"]]
                    self.assertEqual(" ".join(rows), stop["name"])
                    expected.extend(rows)
                    self.assertTrue(label.attached(stop, plate.stops))
                    for bounds in label.backings:
                        x, y, u, v = bounds
                        rectangles.append((round(u-x, 6), round(v-y, 6)))
                        # Include the actual .45 pt border and press casings.
                        painted = box(*bounds).buffer(.225)
                        self.assertGreater(painted.distance(plate.clearance.roads), 2.3/2)
                        self.assertGreater(painted.distance(streams), 2.15/2)
                        self.assertGreater(painted.distance(plate.clearance.route), 6/2)
                        self.assertTrue(painted.disjoint(plate.clearance.water))
                self.assertEqual(names, expected)
                # Frieze scale ticks have the same border but a height of just 2 pt.
                drawn = [op.split() for op in ops if "0.45 w " in op and " re B " in op]
                self.assertEqual([(float(op[-5]), float(op[-4])) for op in drawn if float(op[-4]) > 2], rectangles)

    def test_stream_only_and_targeted_leader(self):
        spec, data = plan("copper-vale", edition="classic", composition="folio", symbols="round",
                          needs=["paper", "water", "large_type"])
        target = dict(sheet=1, feature="route-start", action="leaders")
        repair = dict(placement="leaders", base="preferred", targets=[target])
        with TemporaryDirectory() as tmp, patch.object(press, "render", wraps=press.render) as draw:
            versions = atlas.render_atlas(spec, data, Path(tmp), repair=repair)
            self.assertEqual(versions["stream_clearance"], "1")
            self.assertNotIn("road_clearance", versions)
            first = draw.call_args.args[2][0]
            self.assertTrue(first.labels["route-start"].leader)
            streams = MultiLineString([p for k, p in first.paths if k == "stream"])
            for label in first.labels.values():
                self.assertEqual(label.size, 14)
                self.assertGreater(streams.distance(box(*label.bounds)), 1.5)
            page = PdfReader(Path(tmp) / "atlas.pdf").pages[0]
            self.assertEqual(page.get_contents().get_data().count(b"/Wash gs "), len(first.stops))

    def test_search_exhaustion_and_unsupported_stage(self):
        spec, data = plan("copper-vale", road_clearance=True)
        with patch.object(network, "VISIT_LIMIT", 0), patch.object(press, "render"):
            versions = atlas.render_atlas(spec, data, None)
            self.assertIn("1:preferred:limited:retained", versions["stream_clearance_fallback"])
            data["proposal"]["answers"]["lettering"] = "compositor"
            with self.assertRaisesRegex(ValueError, "supported atlas press"):
                atlas.render_atlas(spec, data, None)
