"""A6 independent probes. Construct controlled PDF marks without importing a producer."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler import pdf_fixtures as pdf

from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate import registry, pdf as proof


def survey():
    return dict(
        profile_id="atlas-survey-v1", revision=1, title="Field survey", purpose="crossings",
        palette=dict(paper="#FBF9EE", ink="#183C35", water="#A6D8E0", land="#F4EEDC", route="#B5361D",
                     road="#FFF9E7", stream="#327D96", contour="#BE9E77", woodland="#D4E3C9"),
        media=["print", "web"], scales=[20000, 25000, 30000, 40000, 50000], grayscale=False,
        roles=dict(route="focus", stop="reference", road="context", stream="context", water="context",
                   contour="context", woodland="context"),
        legend=dict(route="Trail", stop="Stop", road="Road", stream="Stream",
                    water="Water", contour="Contour", woodland="Woodland"),
        symbols=dict(route="cased-line", stop="circle", road="double-line", stream="line",
                     water="fill", contour="line", woodland="fill"),
        typography=dict(family="Arial", print_pt=11, web_svg_units=11),
        layout=dict(print="spread", web="viewport", overlap=.2, frame_pt=[342, 468]),
        license="Synthetic test data, permitted for project testing", permitted_use="local-synthetic-test")


class RegistryTests(TestCase):
    def test_rehashed_presentation_cannot_change_required_meaning(self):
        base = survey()
        self.assertEqual(registry.inspect_profile(base | {"sha256": digest(base)})["verdict"], "pass")
        for key, field, wrong in (("roles", "route", "context"), ("symbols", "road", "line"),
                                  ("legend", "water", "Forest"), ("palette", "route", "#F4EEDC"),
                                  ("layout", "overlap", .1), ("typography", "print_pt", 4)):
            changed = deepcopy(base)
            changed[key][field] = wrong
            result = registry.inspect_profile(changed | {"sha256": digest(changed)})
            with self.subTest(key=key):
                self.assertEqual(result["verdict"], "fail")
                self.assertIn(key, [item["element"] for item in result["findings"]])
                self.assertFalse(result["accepted"])
        for wrong in (dict(license="unknown"), dict(media=["web"]), dict(scales=[1000]),
                      dict(grayscale=True), dict(profile_id="unknown"), dict(revision=True)):
            changed = base | wrong
            result = registry.inspect_profile(changed | {"sha256": digest(changed)})
            self.assertEqual(result["verdict"], "fail")

    def test_simulated_separations_remain_diagnostics(self):
        ink = registry.palette_metrics(registry._palette("atlas-ink-v1"))
        heath = registry.palette_metrics(registry._palette("atlas-heath-v1"))
        self.assertEqual(set(ink), {"unaltered", "protan", "deutan", "tritan"})
        self.assertTrue(all(item["water_woodland_gray_deltaL"] > 9 for item in ink.values()))
        self.assertLess(heath["unaltered"]["water_woodland_gray_deltaL"], 1)
        self.assertLess(heath["deutan"]["route_stream_delta_e76"], heath["unaltered"]["route_stream_delta_e76"])

    def test_north_bluff_backing_masks_the_actual_trail(self):
        # Rebuild just the Copper Vale sheet 2 trail and the observed label backing.
        # Other layers are intentionally absent. This isolates the pixel probe.
        raw = (ROOT / "fixtures/copper-vale.geojson").read_bytes()
        control = registry._controls("copper-vale", raw)[1]
        trail = [(x+36, y+92) for x, y in control["objects"]["route"][1].coords]
        colors = survey()["palette"]
        with pdf.open() as doc:
            doc.new_page(width=450, height=666)
            page = doc.new_page(width=450, height=666)
            page.draw_polyline(trail, color=(181/255, 54/255, 29/255), width=2.5, closePath=False)
            before = registry._report()
            with proof.open(stream=doc.tobytes()) as candidate:
                registry._visible(candidate[1], control, colors, before)
            self.assertEqual(before["observations"][0]["longest_gap"], 0)
            page.draw_rect((259, 294.8, 320, 308.8), color=None, fill=(1, 1, 1), fill_opacity=.86)
            after = registry._report()
            with proof.open(stream=doc.tobytes()) as candidate:
                registry._visible(candidate[1], control, colors, after)
            self.assertGreaterEqual(after["observations"][0]["longest_gap"], 12)
            self.assertTrue(any(row["element"] == "trail" and row["page"] == 2 for row in after["findings"]))

    def test_trim_is_measured_on_the_modified_sheet(self):
        with pdf.open() as doc:
            for _ in range(2):
                page = doc.new_page(width=450, height=666)
                page.set_trimbox(pdf.Rect(9, 9, 441, 657))
            original = doc.tobytes()
        changed = registry._alter(original, 2, "clipped-sheet")
        report = registry._inspect(changed, "copper-vale", "atlas-survey-v1")
        self.assertEqual([f["page"] for f in report["findings"] if f["element"] == "sheet"], [2])
        self.assertFalse(report["accepted"])

    def test_unavailable_or_incomplete_suite_never_passes(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"atlas.pdf"
            for _ in range(2):
                result = registry.inspect_pdf(path, "juniper-wash", "atlas-survey-v1")
                self.assertEqual(result["verdict"], "unverified")
                self.assertFalse(result["accepted"])
                path.write_bytes(b"unreadable")
        with self.assertRaises(ValueError):
            registry.blind_suite({})
