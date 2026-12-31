"""Run both painters with their original preparation, labeling and raster calls disabled."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from PIL import Image, ImageColor
from pypdf import PdfReader
from pyproj import Transformer
from shapely.geometry import Point, box

from chart_chandler.contracts import ROOT, digest
from chart_chandler.data.atlas import read
from chart_chandler.design import atlas as original
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.pilot_schedule import STAGES
from chart_chandler.renderers import atlas, typefaces
from chart_chandler.renderers.print import compositor, poppler, press, vector


REQUEST = dict(geography={"source": "reed-fen"}, audience="Walkers",
               purpose="Find stops along the route.", layout="overview", page_budget=1,
               needs=["paper", "water"], imprint="neutral", edition="field", composition="folio",
               symbols="diamond", pipeline="press", inks="alternative",
               preparation="survey", lettering="compositor", rasterizer="poppler")


class DispatchTests(TestCase):
    def test_group_is_complete_and_bound(self):
        for field in (*STAGES, "pipeline", "symbols", "inks", "composition", "edition", "imprint"):
            for value in (None, "unsupported"):
                request = REQUEST.copy()
                if value:
                    request[field] = value
                else:
                    del request[field]
                self.assertEqual(propose(request)["status"], "needs_input", field)
        profiles, specs = set(), set()
        for choice in product(*STAGES.values()):
            proposal = propose(REQUEST | dict(zip(STAGES, choice, strict=True)))
            spec, = drafts(proposal)
            self.assertEqual(resolve(spec), proposal)
            specs.add(digest(spec))
            profiles.add(proposal["design"]["profile_sha256"])
        self.assertEqual((len(specs), len(profiles)), (8, 8))

    def test_no_implicit_substitution(self):
        with TemporaryDirectory() as tmp, patch.object(poppler, "_BINARY", Path(tmp)/"unapproved"):
            for installed in (False, True):
                if installed:
                    poppler._BINARY.write_bytes(b"wrong binary")
                with self.assertRaisesRegex(ValueError, "pinned"):
                    poppler.raster(b"", 0, 300)
        for index, dpi in ((-1, 300), (1, 72), (6, 300)):
            with self.assertRaisesRegex(ValueError, "page"):
                poppler.raster(b"", index, dpi)

    def test_requested_poppler_fails_before_painting_when_unavailable(self):
        with (patch.object(vector, "raster", side_effect=AssertionError),
              patch.object(press, "raster", side_effect=AssertionError),
              patch.object(atlas, "local_font", side_effect=AssertionError)):
            for engine in ("press", "reportlab"):
                spec, = drafts(propose(dict(REQUEST, pipeline=engine)))
                plan = plan_for(spec, json.loads(read("reed-fen", ROOT)))
                for installed in (False, True):
                    with self.subTest(engine=engine, installed=installed), TemporaryDirectory() as tmp:
                        binary = Path(tmp) / "pdftoppm"
                        if installed:
                            binary.write_bytes(b"wrong binary")
                        output = Path(tmp) / "output"
                        output.mkdir()
                        with (patch.object(poppler, "_BINARY", binary),
                              self.assertRaisesRegex(ValueError, "pinned pdftoppm")):
                            atlas.render_atlas(spec, plan, output)
                        self.assertEqual(list(output.iterdir()), [])

    def test_classic_repair_attaches_direct_names_to_the_intended_stop(self):
        # These crowded overviews can clear all collisions while placing
        # Quarry Steps or Sun Gap closer to the adjacent stop.
        face = press.Font("Helvetica-Bold")
        for source, strategy in (("copper-vale", "leaders"), ("cedar-bench", "alternates")):
            request = dict(REQUEST, geography={"source": source}, lettering="classic", rasterizer="pdfium")
            spec, = drafts(propose(request))
            plan = plan_for(spec, json.loads(read(source, ROOT)))
            for size in (11, 14):
                plate = atlas.Plate(plan["features"], plan["pages"][0], face, strategy,
                                    preparation="survey", size=size)
                self.assertEqual(set(plate.labels), set(plan["pages"][0]["stops"]))
                for stop in plate.stops:
                    label = plate.labels[stop["id"]]
                    if label.leader:
                        self.assertEqual(label.leader[0], stop["point"])
                        self.assertTrue(box(*label.bounds).covers(Point(label.leader[1])))
                        continue
                    # Helvetica Bold PDF text cell, independent of the backing.
                    span = box(label.x, label.baseline - .793*size,
                               label.x + label.width, label.baseline + .207*size)
                    other = min(span.distance(Point(s["point"])) for s in plate.stops if s != stop)
                    self.assertLess(span.distance(Point(stop["point"])), other,
                                    (source, size, stop["name"]))

    def test_portable_dispatch_uses_survey_compositor_and_pdfium(self):
        source = json.loads(read("reed-fen", ROOT))
        stops = [f for f in source["features"] if f["properties"]["kind"] == "stop"]
        self.assertEqual(len(stops), 8)
        control = Transformer.from_crs(4326, 32626, always_xy=True)
        # Only this ReportLab exercise injects bundled fonts. The real Field
        # edition runs below, on machines with its licensed local typefaces.
        faces = {"Trebuchet MS": "LiberationSans-Regular.ttf", "Trebuchet MS Bold": "LiberationSans-Bold.ttf"}

        def bundled(name):
            return typefaces.FOLDER / faces[name]

        for engine, painter, other in (("press", press, vector), ("reportlab", vector, press)):
            with (self.subTest(engine=engine), TemporaryDirectory() as tmp,
                  patch.object(original, "project", side_effect=AssertionError),
                  patch.object(original, "sheets", side_effect=AssertionError),
                  patch.object(atlas.Plate, "_prepare", side_effect=AssertionError),
                  patch.object(atlas, "_layout", side_effect=AssertionError),
                  patch.object(atlas, "local_font", side_effect=bundled if painter is vector else AssertionError),
                  patch.object(compositor, "layout", wraps=compositor.layout) as layout,
                  patch.object(other, "raster", side_effect=AssertionError),
                  patch.object(poppler, "raster", side_effect=AssertionError),
                  patch.object(painter, "raster", wraps=painter.raster) as raster):
                spec, = drafts(propose(dict(REQUEST, pipeline=engine, rasterizer="pdfium")))
                plan = plan_for(spec, source)
                output = Path(tmp)
                tools = atlas.render_atlas(spec, plan, output)
                self.assertIn(engine, tools)
                self.assertEqual(tools["preparation"], "survey")
                self.assertEqual(tools["lettering"], "compositor")
                self.assertEqual(tools["rasterizer"], "pdfium")
                self.assertIn("pypdfium2", tools)
                self.assertNotIn("pdftoppm_sha256", tools)
                layout.assert_called_once()
                raster.assert_called_once_with((output / "atlas.pdf").read_bytes(), 0, 300)

                # Measure the Folio recto frame from the top left of the bleed
                # sheet, independently of both painters and Survey. The left
                # inset includes 9 pt of bleed and 54 pt of binding clearance.
                # ADR-030 sets the top inset below the running head to 56 pt.
                left_pt, top_pt = 63, 56
                dpi = 300
                pixels_per_pt = dpi / 72
                page, = plan["pages"]
                west, _, _, north = page["extent"]
                pixels_per_metre = dpi / (.0254 * page["scale"])
                ink = ImageColor.getrgb(spec["style"]["palette"]["ink"])
                pdf, = PdfReader(output / "atlas.pdf").pages
                names = pdf.extract_text().splitlines()
                with Image.open(output / "page-01.png") as image:
                    self.assertEqual(image.size, (2775, 2250))
                    for stop in stops:
                        x, y = control.transform(*stop["geometry"]["coordinates"])
                        col = int(left_pt * pixels_per_pt + (x-west) * pixels_per_metre)
                        row = int(top_pt * pixels_per_pt + (north-y) * pixels_per_metre)
                        # The 4 pt Field diamond covers the axes at 2.5 pt from
                        # centre and leaves the four corners outside its fill.
                        step = round(2.5 * pixels_per_pt)
                        for dx, dy in product((-step, 0, step), repeat=2):
                            painted = image.getpixel((col+dx, row+dy)) == ink
                            self.assertEqual(painted, dx == 0 or dy == 0, (stop["id"], dx, dy))
                        self.assertIn(stop["properties"]["name"], names)

    @skipUnless(poppler._BINARY.is_file() and (atlas.FONT_DIR / "Trebuchet MS Bold.ttf").is_file(),
                "Optional local Poppler build and Field typeface")
    def test_independent_stages_repeat_without_original_implementations(self):
        with (patch.object(original, "project", side_effect=AssertionError),
              patch.object(original, "sheets", side_effect=AssertionError),
              patch.object(atlas.Plate, "_prepare", side_effect=AssertionError),
              patch.object(atlas, "_layout", side_effect=AssertionError),
              patch.object(vector, "raster", side_effect=AssertionError),
              patch.object(press, "raster", side_effect=AssertionError)):
            for engine in ("press", "reportlab"):
                spec, = drafts(propose(dict(REQUEST, pipeline=engine)))
                plan = plan_for(spec, json.loads(read("reed-fen", ROOT)))
                results = []
                for _ in range(2):
                    with TemporaryDirectory() as tmp:
                        root = Path(tmp)
                        tools = atlas.render_atlas(spec, plan, root)
                        self.assertNotIn("pypdfium2", tools)
                        self.assertEqual(tools["pdftoppm_sha256"], poppler.identity()["pdftoppm_sha256"])
                        results.append([sha256((root/name).read_bytes()).digest()
                                        for name in ("atlas.pdf", "page-01.png")])
                self.assertEqual(*results)
