"""A6. Exchange delivered names and rerasterize so hashes and pixels agree."""
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from pypdf import PdfWriter

from chart_chandler.contracts import save
from chart_chandler.evaluate import atlas, pdf


class StopNameTests(TestCase):
    def test_reed_fen_swapped_names_on_independently_rendered_sheets(self):
        # The worker only creates a specimen. Inspect the actual PDF and
        # raster after swapping adjacent names, leaving all dots unmoved.
        from chart_chandler.intake import propose
        from chart_chandler.intake.bridge import drafts
        from chart_chandler.workflow import stages

        request = dict(geography={"source": "reed-fen"}, audience="Walkers", purpose="Find stops along the route.",
                       layout="series", page_budget=2, needs=["paper", "water"], imprint="neutral", edition="field",
                       composition="folio", symbols="diamond", pipeline="press", inks="alternative",
                       preparation="survey", lettering="compositor", rasterizer="pdfium")
        spec, = drafts(propose(request))
        folder = Path(self.enterContext(TemporaryDirectory()))
        callbacks = stages({"hash": "1"*64})
        paths = {}
        for role in ("source", "design", "render"):
            out = folder/role
            out.mkdir()
            options = {"repair": {"placement": "leaders"}} if role == "render" else {}
            callbacks[role](spec, paths, out, **options)
            paths[role] = out
        art = paths["render"]
        path = art/"atlas.pdf"
        original = path.read_bytes()
        run = atlas.read(art, "run.json")

        def inspect():
            report = atlas.inspect_atlas(spec, art, paths["source"])
            self.assertFalse(report["accepted"])
            return {item["id"]: item for item in report["checks"]}

        def replace_sheets(writer):
            writer.write(path)
            raw = path.read_bytes()
            for index in range(2):
                png = art/f"page-{index+1:02}.png"
                pdf.raster(raw, index, 300).save(png, dpi=(300, 300))
                run["sha256"][png.name] = atlas.digest(png)
            run["sha256"][path.name] = atlas.digest(path)
            save(art/"run.json", run)

        for code, item in inspect().items():
            expected = "unverified" if code in {"RUN-01", "VIS-01"} else "pass"
            self.assertEqual(item["verdict"], expected, item)

        # The first pair is 63.48 pt apart. The second is 63.09 pt apart
        # and Crane Bay uses a leader. Both are within the old 100 pt limit.
        for n, first, second, gate, reason in (
            (0, "Weir", "Avocet", "LBL-01", "not closest"),
            (1, "Crane Bay", "Heron", "GEO-02", "leader misses"),
        ):
            with self.subTest(page=n+1):
                writer = PdfWriter(clone_from=BytesIO(original))
                page = writer.pages[n]
                stream = page.get_contents()
                ops = list(stream.operations)
                names = [args for args, op in ops if op == b"Tj"]
                a, = [args for args in names if args[0] == first]
                b, = [args for args in names if args[0] == second]
                a[0], b[0] = b[0], a[0]
                stream.operations = ops
                page.replace_contents(stream)
                replace_sheets(writer)
                result = inspect()
                for code in ("SRC-01", "DEL-01", "PRT-01", "PRT-02", "PRT-03", "GEO-01"):
                    self.assertEqual(result[code]["verdict"], "pass", result[code])
                self.assertEqual(result[gate]["verdict"], "fail", result[gate])
                self.assertIn(reason, result[gate]["observation"])

        # Keep both correct direct labels. Paint a false leader from Weir
        # to Avocet, changing just the ink weight to evade width-only checks.
        # Reverse the path and change both widths to test endpoint discovery.
        for backing, commands in ((2.25, "198.028313 386.127216 m 259.68 416 l"),
                                  (2.30, "259.68 416 m 198.028313 386.127216 l")):
            writer = PdfWriter(clone_from=BytesIO(original))
            page = writer.pages[0]
            stream = page.get_contents()
            palette = spec["style"]["palette"]
            connector = "\n"
            for role, width in (("paper", backing), ("ink", .80)):
                rgb = " ".join(f"{c/255:.6f}" for c in bytes.fromhex(palette[role][1:]))
                connector += f"q {rgb} RG {width} w {commands} S Q\n"
            stream.set_data(stream.get_data() + connector.encode("ascii"))
            page.replace_contents(stream)
            replace_sheets(writer)
            result = inspect()
            for code in ("DEL-01", "PRT-02"):
                self.assertEqual(result[code]["verdict"], "pass", result[code])
            self.assertEqual(result["PRT-03"]["verdict"], "fail", result["PRT-03"])
            self.assertIn("Invalid label leader", result["PRT-03"]["observation"])

    @skipUnless(os.getenv("CHART_BROWSER_TESTS") or os.getenv("CHART_CHANDLER_NATIVE"),
                "Set CHART_BROWSER_TESTS=1 with Chromium installed")
    def test_browser_rejects_reweighted_leader(self):
        from chart_chandler.design.briefs import draft
        from chart_chandler.workflow import stages

        spec = draft("copper-vale-woodland", "web")
        folder = Path(self.enterContext(TemporaryDirectory()))
        callbacks = stages({"hash": "1"*64})
        paths = {}
        for role in ("source", "design", "render"):
            out = folder/role
            out.mkdir()
            callbacks[role](spec, paths, out)
            paths[role] = out
        art = paths["render"]
        sheets, _ = atlas.web_sheets(spec, art, 1)
        self.assertTrue(all(sheet["leaders"] for sheet in sheets))
        path = art/"index.html"
        css = 'polyline[stroke-width="0.75"]{stroke-width:.8px!important}'
        path.write_text(path.read_text().replace("</style>", css + "</style>"))
        run = atlas.read(art, "run.json")
        run["sha256"][path.name] = atlas.digest(path)
        save(art/"run.json", run)
        report = atlas.inspect_atlas(spec, art, paths["source"])
        checks = {r["id"]: r for r in report["checks"]}
        self.assertEqual(checks["DEL-01"]["verdict"], "pass")
        self.assertEqual(checks["WEB-01"]["verdict"], "fail")
        self.assertIn("Invalid label leader", checks["WEB-01"]["observation"])

    def test_tied_or_misdirected_leader_cannot_explain_a_distant_name(self):
        sheet = dict(page=1, frame=atlas.FRAME, labels=[dict(name="West", box=(42, 90, 62, 100)),
                                                        dict(name="East", box=(90, 90, 108, 100))],
                     symbols=[dict(box=(20, 80, 28, 88)), dict(box=(76, 80, 84, 88))], layers={})
        controls = [dict(stops={"a": ("West", (24, 84)), "b": ("East", (80, 84))}, objects={})]
        with self.assertRaisesRegex(atlas.PlacementDefect, "not closest"):
            atlas.check_marks([sheet], controls, {})
        good = [(24, 84), (42, 90)]
        atlas.check_marks([sheet | {"leaders": [good]}], controls, {})
        for lines in ([good, good], [[(25, 84), (42, 90)]], [[(80, 84), (42, 90)]], [[(24, 84), (71, 90)]]):
            with self.subTest(lines=lines), self.assertRaisesRegex(ValueError, "leader"):
                atlas.check_marks([sheet | {"leaders": lines}], controls, {})
