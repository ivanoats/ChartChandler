"""Adversarial changes to actual San Juan proof bytes, with consistent manifests."""
from io import BytesIO
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import FloatObject

from chart_chandler.contracts import ROOT, save
from chart_chandler.evaluate import digest, pdf, salish


class SalishTests(TestCase):
    def specimen(self, medium):
        from chart_chandler.salish import draft, stages

        spec = draft(medium)
        folder = Path(self.enterContext(TemporaryDirectory()))
        callbacks = stages()
        paths = {}
        for role in ("source", "design", "render"):
            out = folder / role
            out.mkdir()
            callbacks[role](spec, paths, out)
            paths[role] = out
        return spec, paths["render"], paths["source"]

    def inspect(self, specimen, *failed):
        spec, art, source = specimen
        run = json.loads((art / "run.json").read_bytes())
        for name in run["sha256"]:
            run["sha256"][name] = digest(art / name)
        save(art / "run.json", run)
        report = salish.evaluate(spec, art, source)
        self.assertFalse(report["accepted"])
        self.assertEqual(salish.automated_pass(report, spec["medium"]), not failed, report)
        observed = {c["id"]: c["verdict"] for c in report["checks"]}
        for key in ("VIS-01", "RUN-01"):
            self.assertEqual(observed[key], "unverified")
        self.assertEqual(observed["DEL-01"], "pass")
        for key in failed:
            self.assertEqual(observed[key], "fail", report)
        return report

    def recovery(self, medium):
        from chart_chandler.runner import Busy
        from chart_chandler.runner.policies import SALISH_VERSION
        from chart_chandler.salish import draft, permit
        from chart_chandler.workflow import Factory

        spec = draft(medium)
        root = Path(self.enterContext(TemporaryDirectory()))
        factory = Factory(root)

        def enqueue():
            return factory.jobs.enqueue(spec, permit(spec), version=SALISH_VERSION)

        def complete(job):
            status = Factory(root).work(job)
            self.assertEqual(status["state"], "BLOCKED")
            self.assertEqual(status["repairs"], {})
            paths = {k: root / v for k, v in status["outputs"].items()}
            qa = (paths["evaluate"] / "evaluation.json").read_bytes()
            self.assertTrue(salish.automated_pass(json.loads(qa), medium))
            return paths["render"], qa

        clean, expected = complete(enqueue())
        for side in ("before", "after"):
            with self.subTest(medium=medium, crash=side):
                job = enqueue()
                child = subprocess.run([sys.executable, __file__, str(root), job, side],
                                       env={**os.environ, "PYTHONPATH": str(ROOT / "services/factory")},
                                       timeout=45, check=False)
                self.assertEqual(child.returncode, 42)
                status = factory.jobs.status(job)
                self.assertEqual(status["state"], "RENDERING")
                self.assertNotIn("render", status["outputs"])
                with self.assertRaises(Busy):
                    factory.work(job)
                # Simulate lease expiry after the dead worker's claim is confirmed.
                with factory.jobs._transaction() as db:
                    row = db.execute("UPDATE jobs SET expires=0 WHERE id=? AND lease IS NOT NULL", (job,))
                    self.assertEqual(row.rowcount, 1)
                recovered, qa = complete(job)
                actions = [e["detail"] for e in factory.jobs.events(job) if e["state"] == "RENDERING"]
                self.assertEqual(actions, ["start", "recover", "checkpoint"])
                self.assertTrue(salish.verify_pair(clean, recovered, medium))
                self.assertEqual(expected, qa)

    def test_print_recovery(self):
        self.recovery("print")

    def test_print_repeats_and_source(self):
        specimen = self.specimen("print")
        _, art, source = specimen
        report = self.inspect(specimen)
        report["checks"].pop()
        self.assertFalse(salish.automated_pass(report, "print"))
        _, repeat, _ = self.specimen("print")
        self.assertTrue(salish.verify_pair(art, repeat, "print"))
        self.assertFalse(salish.verify_pair(art, art, "print"))
        png = art / "page-01.png"
        with Image.open(png) as image:
            altered = image.copy()
        altered.putpixel((10, 10), (255, 0, 255))
        altered.save(png, dpi=(300, 300))
        self.inspect(specimen, "PRT-02")
        self.assertFalse(salish.verify_pair(art, repeat, "print"))
        data = json.loads((source / "snapshot.json").read_bytes())
        data["features"][-1]["geometry"]["coordinates"][0] += .001
        save(source / "snapshot.json", data)
        self.inspect(specimen, "GEO-01", "SRC-01")

    def test_repainted_pdf(self):
        specimen = self.specimen("print")
        _, art, _ = specimen
        path = art / "atlas.pdf"
        original = path.read_bytes()
        writer = PdfWriter(clone_from=BytesIO(original))
        page = writer.pages[0]
        stream = page.get_contents()
        ops = list(stream.operations)
        names = {"Shaw": "Orcas", "Orcas": "Shaw"}
        for args, op in ops:
            if op == b"Tj" and args[0] in names:
                args[0] = type(args[0])(names[args[0]])
        stream.operations = ops
        page.replace_contents(stream)
        writer.write(path)
        pdf.raster(path.read_bytes(), 0, 300).save(art / "page-01.png", dpi=(300, 300))
        result = self.inspect(specimen, "LBL-01")
        self.assertEqual([c["id"] for c in result["checks"] if c["verdict"] == "fail"], ["LBL-01"])

    def test_print_departure(self):
        specimen = self.specimen("print")
        _, art, _ = specimen
        path = art / "atlas.pdf"
        original = path.read_bytes()
        for damage, reason in (("east", "point west"), ("land", "crosses land"),
                               ("origin", "detached"), ("legend", "Missing schematic"),
                               ("obscure", "ink obscured")):
            with self.subTest(damage=damage):
                writer = PdfWriter(clone_from=BytesIO(original))
                page = writer.pages[0]
                stream = page.get_contents()
                ops = list(stream.operations)
                for i, (args, op) in enumerate(ops):
                    if op == b"Tj" and damage == "legend" and "schematic" in args[0]:
                        args[0] = type(args[0])("Orcas to Friday Harbor")
                    if op not in (b"m", b"l"):
                        continue
                    x, y = round(float(args[0]) - 45), round(540 - float(args[1]))
                    if damage == "land" and (x, y) == (357, 87):
                        args[1] = FloatObject(540 - 77)
                    if damage == "origin" and op == b"m" and (x, y) == (366, 79) and ops[i-2] == ([3], b"w"):
                        args[0] = FloatObject(45 + 361)
                    if damage == "east" and op == b"m" and (x, y) == (327, 84):
                        args[0] = FloatObject(45 + 345)
                if damage == "obscure":
                    ops += [([FloatObject(1)], b"g"), (list(map(FloatObject, (370, 448, 30, 15))), b"re"), ([], b"f")]
                stream.operations = ops
                page.replace_contents(stream)
                writer.write(path)
                pdf.raster(path.read_bytes(), 0, 300).save(art / "page-01.png", dpi=(300, 300))
                result = self.inspect(specimen, "GEO-02")
                gate = next(c for c in result["checks"] if c["id"] == "GEO-02")
                self.assertIn(reason, gate["observation"])

    @skipUnless(os.getenv("CHART_BROWSER_TESTS") or os.getenv("CHART_CHANDLER_NATIVE"),
                "Set CHART_BROWSER_TESTS=1 with Chromium installed")
    def test_offline_web(self):
        self.recovery("web")
        specimen = self.specimen("web")
        self.inspect(specimen)
        path = specimen[1] / "index.html"
        original = path.read_text()
        for damage, failed in (
            ("<style>.west{opacity:0!important}</style>", "GEO-02"),
            ("<style>.departure{stroke-opacity:0!important}</style>", "GEO-02"),
            ("<style>.departure-tip{fill-opacity:0!important}</style>", "GEO-02"),
            ("<script>document.querySelector('.departure').points[2].y=77</script>", "GEO-02"),
            ("<script>document.querySelector('.departure-tip').points[0].x=345</script>", "GEO-02"),
            ("<script>document.querySelector('.departure').points[0].x=361</script>", "GEO-02"),
            ("<style>.land{opacity:0!important}</style>", "GEO-02"),
            ("<style>.crossing{transform:translate(4px,0)!important}</style>", "GEO-02"),
            ("<style>.scale-bar{transform:scaleX(0.75)!important}</style>", "GEO-04"),
            ("<style>.terminal-label{transform:translate(55px,0)!important}</style>", "LBL-01"),
            ("<style>.credit{opacity:0!important}</style>", "SRC-01"),
            ("<script>document.addEventListener('keydown',e=>e.stopImmediatePropagation(),true)</script>", "WEB-01"),
        ):
            with self.subTest(damage=damage):
                path.write_text(original + damage)
                self.inspect(specimen, failed)


if __name__ == "__main__":
    # Use the real adapters, terminating the child during durable render publication.
    from chart_chandler.workflow import Factory

    _, root, job, side = sys.argv
    original = Path.rename

    def interrupted(source, target):
        manifest = source / "manifest.json"
        if manifest.is_file() and json.loads(manifest.read_bytes())["stage"] == "render":
            if side == "after":
                original(source, target)
            os._exit(42)
        return original(source, target)

    Path.rename = interrupted
    Factory(Path(root)).work(job)
