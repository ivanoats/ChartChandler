"""A6. Read the printed names and linework, independently of placement plans."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject
from shapely import LineString

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.evaluate import atlas, diversity_marks, network_clearance as network, planned
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import stages


def brief(name="crossings"):
    answers = json.loads((ROOT / f"examples/agents/{name}.json").read_bytes())
    if "water" not in answers["needs"]:
        answers["needs"].append("water")
    return dict(answers, stream_clearance=True, road_clearance=True)


class PressClearance(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def offer(self, answers):
        record = design.offer(propose(answers), self.root/"offer", explore=True)
        self.assertEqual(len(record["options"]), 3)
        for option in record["options"]:
            request = planned.binding(option["spec"])
            self.assertEqual(request["answers"], answers | option["proposed_additions"])
            self.assertEqual(request["answers"]["lettering"], "classic")
        return record["options"]

    def render(self, spec):
        callbacks = stages(dict(hash="a"*64))
        paths = {key: self.root/digest(spec)/key for key in ("source", "design", "render")}
        for key, path in paths.items():
            path.mkdir(parents=True)
            callbacks[key](spec, paths, path)
        art = paths["render"]
        controls = atlas.controls(spec, art, paths["source"])
        sheets = atlas.layout(spec, art, len(controls))
        return art, paths["source"], sheets, controls

    def check_proof(self, option):
        spec = option["spec"]
        art, source, sheets, controls = self.render(spec)
        marks = diversity_marks.measure(spec, art, source)
        atlas.label_check(sheets, controls[0]["frame"])
        combined = "road_clearance" in planned.binding(spec)["answers"]
        versions = atlas.read(art, "run.json")["versions"]
        self.assertEqual(versions["stream_clearance"], "1")
        if combined:
            self.assertEqual(versions["road_clearance"], "5")
        for sheet, control, page in zip(sheets, controls, marks["pages"], strict=True):
            self.assertEqual(control["stops"].keys(), page["labels"].keys())
            self.assertEqual(page["symbols"].keys(), page["labels"].keys())
            self.assertEqual(sheet["press_clearance"], option["treatment"]["edition"])
            self.assertEqual(page["shape"], option["treatment"]["stop_symbol"])
            self.assertFalse(network.covered_streams(sheet, control))
            if combined:
                m = network.measure(sheet, control)
                for layer in ("road", "stream", "water"):
                    self.assertEqual(m[layer+"_hits"], 0, m)
                    self.assertEqual(m[layer+"_backings"], 0, m)
                self.assertEqual(m["water_leaders"], 0)
                rows = network.associations(sheet, control)
                for name, row in rows.items():
                    if not row["leader_pt"]:
                        self.assertGreater(min(row["row_center_margins_pt"]), 0, name)
        if combined:
            self.assertTrue(any("rows" in mark for sheet in sheets for mark in sheet["labels"]))
        return art, source, sheets, controls

    def test_crossings_before_and_after_and_forged_clearance(self):
        field = self.offer(brief())[0]
        spec = field["spec"]
        art, source, sheets, controls = self.check_proof(field)
        answers = planned.binding(spec)["answers"].copy()
        del answers["stream_clearance"], answers["road_clearance"]
        old, = drafts(propose(answers), version="0.2")
        previous, _, originals, before = self.render(old)
        self.assertEqual(spec["style"], old["style"])
        self.assertEqual(spec["layers"], old["layers"])
        self.assertEqual([s["stops"] for s in before], [s["stops"] for s in controls])
        measured = [network.measure(s, c) for s, c in zip(originals, before, strict=True)]
        for kind in ("stream_hits", "road_hits", "water_hits"):
            self.assertGreater(sum(m[kind] for m in measured), 0)
        self.assertTrue(any(s["leaders"] for s in sheets))
        # Mutate actual ink operators, then inspect the printed marks without
        # relying on the file digest or raster parity to catch the change.
        wrapped = next(label for label in sheets[0]["labels"] if "rows" in label)
        word = wrapped["rows"][0]["name"].encode().hex()
        first_row = f"<{word}> Tj".encode()
        for original, replacement, reason in (
                (first_row, b"1 0 Td "+first_row, "centered line"),
                (b"/Wash gs", b"", "background"),
                (b"0.45 w", b"0.51 w", "underline"),
                (b"2.15 w", b"1.15 w", "stream casing"),
                (b"2.3 w", b"2.1 w", "road casing"),
                (b"0.75 w", b"0.71 w", "leader")):
            with self.subTest(reason=reason):
                altered = self.root/reason
                altered.mkdir()
                save(altered/"run.json", atlas.read(art, "run.json"))
                with PdfWriter(clone_from=art/"atlas.pdf") as writer:
                    page = writer.pages[0]
                    content = page.get_contents().get_data()
                    self.assertIn(original, content)
                    stream = DecodedStreamObject()
                    stream.set_data(content.replace(original, replacement, 1))
                    page.replace_contents(stream)
                    writer.write(altered/"atlas.pdf")
                with self.assertRaisesRegex(ValueError, reason):
                    atlas.print_sheets(altered, spec, len(controls))
        # A matching manifest and the same press treatment cannot turn the
        # unprotected drawing into an eligible diversity specimen.
        run = atlas.read(art, "run.json")
        for name in ("atlas.pdf", "page-01.png", "page-02.png"):
            (art/name).write_bytes((previous/name).read_bytes())
            run["sha256"][name] = atlas.digest(art/name)
        save(art/"run.json", run)
        atlas.delivery(spec, art)
        with self.assertRaisesRegex(ValueError, "covers a (road|stream)"):
            diversity_marks.measure(spec, art, source)
        run["versions"]["road_clearance"] = "4"
        save(art/"run.json", run)
        with self.assertRaisesRegex(ValueError, "road clearance version"):
            atlas.delivery(spec, art)

    def test_woodland_large_type_on_folio(self):
        option = self.offer(brief("woodland"))[0]
        self.assertEqual(option["treatment"]["composition"], "folio")
        self.assertEqual(option["treatment"]["stop_type_pt"], 14)
        self.check_proof(option)

    def test_copper_vale_overview(self):
        task = dict(brief(), geography={"source": "copper-vale"}, layout="overview", page_budget=1)
        transit = self.offer(task)[2]
        self.assertEqual(transit["treatment"]["edition"], "transit")
        _, _, sheets, _ = self.check_proof(transit)
        self.assertEqual(len(sheets[0]["labels"]), 8)

    def test_stream_only(self):
        task = brief()
        del task["road_clearance"]
        classic = self.offer(task)[1]
        self.assertEqual(classic["treatment"]["edition"], "classic")
        art, _, _, _ = self.check_proof(classic)
        self.assertNotIn("road_clearance", atlas.read(art, "run.json")["versions"])

    def test_unsupported_combinations_even_after_rebinding(self):
        spec = self.offer(brief())[0]["spec"]
        for key, value in (("lettering", "compositor"), ("pipeline", "reportlab"),
                           ("rasterizer", "poppler"), ("preparation", "survey"),
                           ("geography", {"source": "alder-fork"}), ("stream_review", True)):
            altered = deepcopy(spec)
            request = altered["reviewed_proposal"]
            request["answers"][key] = value
            request["answers_sha256"] = digest(request["answers"])
            altered["id"] = f'planned-{request["answers_sha256"]}-print'
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "(?i)stream clearance"):
                planned.binding(altered)

    def test_clearance_includes_painted_border_and_casings(self):
        # Each centreline misses the fill, and each one touches only when
        # both the actual casing and the 0.45 pt trim are counted.
        sheet = dict(page=1, labels=[], leaders=[], backings=[(0, 0, 20, 10)])
        for edition, composition, role, y in (("transit", "folio", "road", 11.5),
                                              ("field", "frieze", "stream", 11.2)):
            control = dict(objects={"line": (role, LineString([(0, y), (20, y)]))})
            printed = dict(sheet, press_clearance=edition, composition=composition)
            self.assertEqual(network.measure(sheet, control)[role+"_backings"], 0)
            self.assertEqual(network.measure(printed, control)[role+"_backings"], 1)
