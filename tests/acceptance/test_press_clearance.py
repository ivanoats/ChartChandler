"""A6. Read the printed names and linework, independently of placement plans."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject
from shapely import LineString, box

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.evaluate import atlas, diversity_marks, network_clearance as network, planned, print_stages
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
        record = design.offer(propose(answers), self.root/("offer-"+digest(answers)), explore=True)
        self.assertEqual(len(record["options"]), 3)
        for option in record["options"]:
            request = planned.binding(option["spec"])
            self.assertEqual(request["answers"], answers | option["proposed_additions"])
            self.assertEqual(request["answers"]["lettering"], "classic")
        return record["options"]

    def render(self, spec, repair=None):
        callbacks = stages(dict(hash="a"*64))
        paths = {key: self.root/digest(spec)/key for key in ("source", "design", "render")}
        for key, path in paths.items():
            path.mkdir(parents=True)
            if key == "render":
                callbacks[key](spec, paths, path, repair=repair)
            else:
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

    def first_operator(self, art, *tokens):
        with PdfReader(art/"atlas.pdf") as reader:
            content = reader.pages[0].get_contents().get_data()
        matches = [line for line in content.splitlines() if all(t in line for t in tokens)]
        self.assertTrue(matches, tokens)
        return matches[0]

    def reject_change(self, spec, art, controls, original, replacement, reason):
        # Check actual PDF ink, independently of manifest hashes or raster parity.
        with TemporaryDirectory(dir=self.root) as folder:
            altered = Path(folder)
            save(altered/"run.json", atlas.read(art, "run.json"))
            with PdfWriter(clone_from=art/"atlas.pdf") as writer:
                page = writer.pages[0]
                content = page.get_contents().get_data()
                self.assertIn(original, content)
                self.assertNotEqual(original, replacement)
                stream = DecodedStreamObject()
                stream.set_data(content.replace(original, replacement, 1))
                page.replace_contents(stream)
                writer.write(altered/"atlas.pdf")
            with self.assertRaisesRegex(ValueError, reason):
                sheets = atlas.print_sheets(altered, spec, len(controls))
                atlas.check_marks(sheets, controls, spec["style"]["palette"])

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
        wrapped = [label for label in sheets[0]["labels"] if "rows" in label]
        self.assertTrue(wrapped, "The first sheet must exercise a wrapped name")
        word = wrapped[0]["rows"][0]["name"].encode().hex()
        first_row = f"<{word}> Tj".encode()
        underline = self.first_operator(art, b"0.45 w", b" m ", b" l ")
        for original, replacement, reason in (
                (underline, b"", "underline"),
                (first_row, b"1 0 Td "+first_row, "centered line"),
                (b"/Wash gs", b"", "background"),
                (b"0.45 w", b"0.51 w", "underline"),
                (b"2.15 w", b"1.15 w", "stream casing"),
                (b"2.3 w", b"2.1 w", "road casing"),
                (b"0.75 w", b"0.71 w", "leader")):
            with self.subTest(reason=reason):
                self.reject_change(spec, art, controls, original, replacement, reason)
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
        art, _, sheets, controls = self.check_proof(transit)
        self.assertEqual(len(sheets[0]["labels"]), 8)
        border = self.first_operator(art, b"0.45 w", b" re B ")
        self.reject_change(transit["spec"], art, controls, border,
                           border.replace(b" re B ", b" re f "), "press label background")

    def test_stream_only(self):
        task = brief()
        del task["road_clearance"]
        classic = self.offer(task)[1]
        self.assertEqual(classic["treatment"]["edition"], "classic")
        art, _, sheets, controls = self.check_proof(classic)
        self.assertNotIn("road_clearance", atlas.read(art, "run.json")["versions"])
        self.assertTrue(all("rows" not in label for label in sheets[0]["labels"]))
        for changed, reason in ((b"/Sans 11 Tf", "edition stop type"), (b"/Strong 10 Tf", "stop size")):
            with self.subTest(changed=changed):
                self.reject_change(classic["spec"], art, controls, b"/Strong 11 Tf", changed, reason)

    def test_backing_after_leader_repair(self):
        repair = dict(placement="leaders", base="preferred",
                      targets=[dict(sheet=1, feature="route-start", action="leaders")])
        for combined in (False, True):
            with self.subTest(combined=combined):
                task = dict(brief(), geography={"source": "copper-vale"}, layout="overview", page_budget=1)
                if not combined:
                    del task["road_clearance"]
                spec = self.offer(task)[0]["spec"]
                art, _, sheets, controls = self.render(spec, repair)
                self.assertEqual(atlas.read(art, "run.json")["versions"]["placement"], "leaders")
                atlas.check_marks(sheets, controls, spec["style"]["palette"])
                self.assertTrue(network.associations(sheets[0], controls[0])["Mill Gate"]["leader_pt"])
                self.reject_change(spec, art, controls, b"/Wash gs", b"", "press label background")

    def test_earlier_road_versions_only_for_ordinary_clearance(self):
        plain = brief()
        press = planned.binding(self.offer(plain)[0]["spec"])["answers"]
        for version in ("3", "4"):
            versions = dict(stream_clearance="1", road_clearance=version)
            print_stages.check_versions(plain, versions)
            with self.assertRaisesRegex(ValueError, "road clearance version"):
                print_stages.check_versions(press, versions)

    def test_partial_clearance_treatments_are_blocked(self):
        stages = dict(imprint="neutral", pipeline="press", preparation="atlas", lettering="classic",
                      rasterizer="pdfium")
        for stage, value in stages.items():
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, "Stream clearance"):
                print_stages.check_request(brief() | {stage: value})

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


class PressContacts(TestCase):
    @staticmethod
    def proof(rows, paths=()):
        """Use measured sheet coordinates in points, independent of the renderer."""
        sheet = dict(page=1, frame=atlas.FRAME, press_clearance="transit", composition="folio",
                     labels=[], symbols=[], leaders=[], layers={}, backings=[])
        control = dict(stops={}, objects={})
        for name, x, y, anchor, tip in rows:
            a, b = anchor
            control["stops"][name] = (name, anchor)
            sheet["symbols"].append(dict(box=(a-4, b-4, a+4, b+4)))
            sheet["labels"].append(dict(name=name, baseline=y+3.8, size=11, box=(x, y-6, x+20, y+6)))
            sheet["backings"].append((x-2, y-7, x+22, y+7))
            if tip:
                sheet["leaders"].append((anchor, tip))
        for kind, points in paths:
            control["objects"][kind] = (kind, LineString(points))
            sheet["layers"][kind] = [points]
        return sheet, control

    def test_stream_only_press_rejects_detachment_and_conflicting_leaders(self):
        direct = ("A", 40, 20, (30, 20), None)
        linked = ("A", 40, 20, (10, 20), (38, 20))
        for rows, paths, reason in (
                ([direct, ("B", 64.2, 20, (94, 20), None)], [], "overlap"),
                ([(*linked[:4], None)], [], "needs a leader"),
                ([linked], [("route", [(20, 10), (20, 30)])], "leader crosses trail"),
                ([linked, ("B", 15, 38, (24, 20), None)], [], "leader crosses another stop or name"),
                ([linked, ("B", 13, 20, (23, 34), None)], [], "leader crosses another stop or name"),
                ([linked, ("B", 16, 35, (26, 9), (26, 28))], [], "leaders cross"),
                ([("A", 115, 20, (20, 20), (113, 20))], [], "leader longer than 90 pt")):
            with self.subTest(rows=rows, reason=reason):
                sheet, control = self.proof(rows, paths)
                with self.assertRaisesRegex(atlas.PlacementDefect, reason):
                    atlas.check_marks([sheet], [control], {})

    def test_stream_only_network_contact_stays_advisory(self):
        sheet, control = self.proof([("A", 40, 20, (30, 20), None)],
                                    [("road", [(44, 10), (44, 30)]), ("stream", [(56, 10), (56, 30)])])
        self.assertIn("1 of 1 stop names cover a stream", atlas.check_marks([sheet], [control], {}))

    def test_rim_adds_to_backing_and_leader_casing_in_checks_and_metrics(self):
        sheet, control = self.proof([("A", 40, 20, (10, 20), (38, 20))])
        sheet["road_clearance"] = "5"
        for composition, edition, radius, edge in (("folio", "transit", .4, 62.225),
                                                   ("frieze", "classic", .275, 62.),
                                                   ("frieze", "field", 0., 62.)):
            for offset in (-.01, .01):
                with self.subTest(composition=composition, edition=edition, offset=offset):
                    # The projected shoreline passes beside the border. A separate
                    # printed edge passes below the leader's 2.25 pt surround.
                    water = box(edge+radius+offset, 16, 70, 24)
                    printed = box(18, 20+1.125+radius+offset, 22, 30)
                    control["objects"] = {"lake": ("water", water)}
                    sample = dict(sheet, press_clearance=edition, composition=composition,
                                  layers={"water": [list(printed.exterior.coords)]})
                    m = network.measure(sample, control)
                    self.assertEqual(m["water_hits"], 0)
                    self.assertEqual(m["water_backings"], int(offset < 0))
                    self.assertEqual(m["water_leaders"], int(offset < 0))
                    issues = network.inspect(sample, control, {"A": (10, 20)})[1]
                    self.assertEqual(len(issues), 2 if offset < 0 else 0)
                    self.assertTrue(all("open water" in issue for issue in issues))
