"""Portable print controls for frame-relative measurements of S13 candidates."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.evaluate.diversity_marks import _page, measure


class DiversityMarks(TestCase):
    def specimen(self, **choices):
        # Exercise the worker only to produce a matching PDF and source.
        from chart_chandler.intake import propose
        from chart_chandler.intake.bridge import drafts
        from chart_chandler.workflow import stages

        request = dict(geography={"source": "reed-fen"}, audience="Walkers", purpose="Find stops along the route.",
                       layout="series", page_budget=2, needs=["paper", "water"], imprint="neutral", edition="field",
                       composition="folio", symbols="diamond", pipeline="press", inks="alternative",
                       preparation="survey", lettering="compositor", rasterizer="pdfium")
        spec, = drafts(propose(request | choices))
        folder = Path(self.enterContext(TemporaryDirectory()))
        callbacks = stages({"hash": "1"*64})
        paths = {}
        for role in ("source", "design", "render"):
            out = folder/role
            out.mkdir()
            options = {"repair": {"placement": "leaders"}} if role == "render" else {}
            callbacks[role](spec, paths, out, **options)
            paths[role] = out
        return spec, paths["render"], paths["source"]

    def test_opposite_frame_positions_preserve_local_measurements(self):
        folio = measure(*self.specimen())
        frieze = measure(*self.specimen(composition="frieze"))
        self.assertEqual(folio["palette"]["route"], "#94194B")
        self.assertEqual(folio["palette"], frieze["palette"])
        self.assertEqual(len(folio["pages"]), 2)
        for left, a, b in zip((63, 36), folio["pages"], frieze["pages"], strict=True):
            self.assertEqual(a["frame"], [left/450, 56/666, (left+342)/450, 524/666])
            self.assertEqual(b["frame"], [left/450, 128/666, (left+342)/450, 596/666])
            self.assertEqual(a["shape"], "diamond")
            self.assertEqual(a["labels"].keys(), a["symbols"].keys())
            self.assertNotEqual(a["labels"], a["symbols"])
            for role in ("labels", "symbols"):
                self.assertEqual(a[role], b[role])
                self.assertTrue(all(0 <= n <= 1 for xy in a[role].values() for n in xy))
        self.assertAlmostEqual(folio["pages"][0]["symbols"]["stop-1"][0], (198.028313-63)/342)

    def test_measurements_are_reproducible_and_bound_to_the_pdf(self):
        spec, art, source = self.specimen(symbols="round", inks="standard")
        result = measure(spec, art, source)
        self.assertEqual(result, measure(spec, art, source))
        self.assertEqual(result["pages"][0]["shape"], "round")
        self.assertNotEqual(result["palette"]["route"], "#94194B")
        path = art/"atlas.pdf"
        path.write_bytes(path.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError, "changed digest"):
            measure(spec, art, source)

    def test_one_point_shift_measures_the_painted_name(self):
        from pypdf import PdfWriter
        from pypdf.generic import FloatObject
        from chart_chandler.contracts import save
        from chart_chandler.evaluate import atlas, pdf

        spec, art, source = self.specimen()
        original = measure(spec, art, source)
        path = art/"atlas.pdf"
        writer = PdfWriter(clone_from=path)
        page = writer.pages[0]
        stream = page.get_contents()
        ops = stream.operations
        i, = [i for i, (args, op) in enumerate(ops) if op == b"Tj" and args[0] == "Weir"]
        offset, operator = ops[i-1]
        self.assertEqual(operator, b"Td")
        offset[0] = FloatObject(offset[0]+1)
        stream.operations = ops
        page.replace_contents(stream)
        writer.write(path)
        run = atlas.read(art, "run.json")
        run["sha256"][path.name] = atlas.digest(path)
        png = art/"page-01.png"
        pdf.raster(path.read_bytes(), 0, 300).save(png, dpi=(300, 300))
        run["sha256"][png.name] = atlas.digest(png)
        save(art/"run.json", run)

        moved = measure(spec, art, source)
        x = original["pages"][0]["labels"]["stop-1"][0]
        observed = moved["pages"][0]["labels"]["stop-1"]
        self.assertAlmostEqual(observed[0] - x, 1/342)
        observed[0] = x
        self.assertEqual(moved, original)


class MeasuredEdges(TestCase):
    def setUp(self):
        self.control = dict(stops={"stop-2": ("North Bluff", (25, 75))})
        self.sheet = dict(page=2, origin=(36, 56), media=(450, 666), frame=(0, 0, 100, 100),
                          labels=[dict(name="North Bluff", box=(30, 30, 50, 42))],
                          symbols=[dict(box=(21, 71, 29, 79))])

    def test_roundoff_only_clamps_the_reported_coordinates(self):
        raw = (-10-5e-8, 94+5e-8, 10-5e-8, 106+5e-8)
        self.sheet["labels"][0]["box"] = raw
        page = _page(self.sheet, self.control, "test-map")
        self.assertEqual(page["labels"]["stop-2"], [0., 1.])
        self.assertEqual(self.sheet["labels"][0]["box"], raw)

    def test_real_excursions_fail_with_the_exact_stop(self):
        for x in (-2e-7, 100+2e-7, float("nan")):
            self.sheet["labels"][0]["box"] = (x-10, 94, x+10, 106)
            with self.subTest(x=x), self.assertRaisesRegex(ValueError, "test-map, page 2, stop stop-2: label centre"):
                _page(self.sheet, self.control, "test-map")

    def test_missing_or_ambiguous_matches_report_the_source_stop(self):
        for field, mark in (("symbols", "symbol"), ("labels", "label")):
            for count in (0, 2):
                reason = f"test-map, page 2, stop stop-2: expected one {mark}.*found {count}"
                with self.subTest(field=field, count=count), self.assertRaisesRegex(ValueError, reason):
                    _page(self.sheet | {field: self.sheet[field]*count}, self.control, "test-map")
