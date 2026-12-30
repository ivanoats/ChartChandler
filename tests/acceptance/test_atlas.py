"""A6 adversarial atlas checks. These synthetic controls do not import a producer."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chart_chandler import pdf_fixtures as pdf
from shapely.geometry import LineString

from chart_chandler.contracts import digest, save
from chart_chandler.evaluate import atlas


class AtlasTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.spec = dict(medium="print", sources=[dict(uri="fixtures/copper-vale.geojson")],
                         print=dict(dpi=300, trim_width_in=6, trim_height_in=9, bleed_in=.125),
                         style=dict(palette={}), acceptance_checks=["GEO-02", "LBL-01"])
        self.sheet = dict(page=1, frame=atlas.FRAME,
                          labels=[dict(name="Mill Gate", box=(30, 50, 95, 64))],
                          symbols=[dict(box=(15, 49, 23, 57))],
                          layers={"route": [[(19, 53), (72, 100)]]})
        self.controls = [dict(stops={"route-start": ("Mill Gate", (19, 53))},
                              objects={"route": ("route", LineString([(19, 53), (72, 100)]))},
                              scale=20000, unit=72/.0254/20000)]

    def test_pdf_intersection_and_clipping_require_actual_ink_bounds(self):
        with pdf.open() as doc:
            for x in (220, 111, 398):
                page = doc.new_page(width=450, height=666)
                page.insert_text((100, 190), "Mill Gate", fontsize=11)
                page.insert_text((x, 190), "Post", fontsize=11)
            doc.save(self.folder/"atlas.pdf")
        first, crowded, clipped = atlas.print_sheets(self.folder, self.spec, 3)
        self.assertIn("2 label bounds clear", atlas.label_check([first]))
        for page, expected in [(crowded, "overlap"), (clipped, "clipped")]:
            with self.assertRaisesRegex(atlas.PlacementDefect, expected):
                atlas.label_check([page])

    def test_symbols_collide_but_missing_or_invisible_text_is_a_different_failure(self):
        atlas.check_marks([self.sheet], self.controls, {})
        for field in ("labels", "symbols", "layers"):
            missing = deepcopy(self.sheet)
            missing[field].clear()
            with self.subTest(field=field), self.assertRaises(ValueError):
                atlas.check_marks([missing], self.controls, {})
        self.sheet["labels"][0]["box"] = (20, 50, 94, 67)
        with self.assertRaisesRegex(atlas.PlacementDefect, "stop symbol"):
            atlas.label_check([self.sheet])
        self.sheet["labels"][0]["box"] = (20, 50, 94, 50)
        with self.assertRaisesRegex(ValueError, "Unmeasurable"):
            atlas.check_marks([self.sheet], self.controls, {})

    def test_changed_routes_and_detached_stops_are_blocking(self):
        moved = deepcopy(self.sheet)
        moved["layers"]["route"][0].insert(1, (19, 94))
        with self.assertRaisesRegex(ValueError, "positions"):
            atlas.check_marks([moved], self.controls, {})
        self.sheet["symbols"][0]["box"] = (24, 63, 32, 71)
        with self.assertRaisesRegex(ValueError, "misplaced"):
            atlas.check_marks([self.sheet], self.controls, {})

    def test_scale_is_measured_independently_of_claims(self):
        self.sheet.update(text=["1:20,000", "500 m"], bars=[70.866])
        atlas.scale([self.sheet], self.controls, None)
        self.sheet["bars"] = [72]
        with self.assertRaisesRegex(ValueError, "bar length"):
            atlas.scale([self.sheet], self.controls, None)
        browser = dict(bars=[dict(length=141.732, label="500 m", unit=2)]*4)
        atlas.scale([self.sheet], self.controls, browser)
        browser["bars"][1]["label"] = "400 m"
        with self.assertRaisesRegex(ValueError, "web bar"):
            atlas.scale([self.sheet], self.controls, browser)

    def test_delivery_does_not_trust_stale_digests(self):
        spec = dict(self.spec, medium="web")
        for name in ("data.geojson", "atlas.json", "index.html"):
            (self.folder/name).write_text("example")
        hashes = {p.name: atlas.digest(p) for p in self.folder.iterdir()}
        save(self.folder/"run.json", dict(version="0.1", spec_sha256=digest(spec),
             source_sha256="1"*64, approval_sha256="2"*64, design_sha256="3"*64,
             versions={"test":"1"}, sha256=hashes))
        atlas.delivery(spec, self.folder)
        (self.folder/"index.html").write_text("changed")
        with self.assertRaisesRegex(ValueError, "digest"):
            atlas.delivery(spec, self.folder)

    def test_unverified_observations_never_trigger_layout_repair(self):
        for mode in ("print", "web"):
            report = atlas.inspect_atlas(dict(self.spec, medium=mode), self.folder, self.folder)
            self.assertFalse(report["accepted"])
            verdicts = {c["id"]:c["verdict"] for c in report["checks"]}
            self.assertEqual(verdicts["SRC-01"], "fail")
            self.assertEqual(verdicts["DEL-01"], "fail")
            for code in ("LBL-01", "VIS-01", "RUN-01"):
                self.assertEqual(verdicts[code], "unverified")
