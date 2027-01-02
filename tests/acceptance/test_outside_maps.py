"""A6. Planted faults in maps the factory did not draw, found from the delivered map alone."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from chart_chandler import cli
from chart_chandler.contracts import ROOT, WORKSPACE
from chart_chandler.outside.color import contrast
from chart_chandler.outside.page import _behind, _label_ground, _review_keyboard, _rivals, _worst, parse_color
from chart_chandler.outside.report import output_folder, paper_size, review

from acceptance.outside import PRINT_FAULTS, SIZE, WEB_FAULTS, picture, printed, website


def found(record):
    return {(f["check"], f["severity"]) for f in record["findings"]}


def reasons(record):
    return {f["problem"]: f["evidence"] for f in record["findings"]}


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def print_review(self, raw, name="case", **options):
        path = self.folder / f"{name}.map"
        path.write_bytes(raw)
        return review(path, self.folder / name, **{"permission": "Synthetic", "size": SIZE, **options})


class PrintReview(Folder):
    def test_each_planted_fault_and_nothing_else(self):
        for fault, expected in PRINT_FAULTS.items():
            with self.subTest(fault):
                record = self.print_review(printed(fault), fault)
                self.assertEqual(found(record), {expected})

    def test_clean_copies_through_rotation_scaling_and_cmyk(self):
        for name, options in dict(plain={}, turned=dict(rotate=90), scaled=dict(scale=4), ink=dict(cmyk=True)).items():
            with self.subTest(name):
                record = self.print_review(printed(**options), name)
                self.assertEqual(record["findings"], [])
                self.assertIn("too fine to sample, 1 in all", " ".join(record["unchecked"]))
                facts, = record["facts"]["pages"]
                self.assertEqual((facts["smallest_text_pt"], facts["lowest_image_ppi"], facts["lines"]), (9, 300, 3))

    def test_faults_survive_an_export_transform(self):
        for fault in ("text-size", "line-width", "image-resolution"):
            with self.subTest(fault):
                self.assertEqual(found(self.print_review(printed(fault, scale=3, rotate=270), fault)), {PRINT_FAULTS[fault]})

    def test_flat_image(self):
        clean = self.print_review(picture(), "clean")
        self.assertEqual(clean["findings"], [])
        self.assertIn("flat image", " ".join(clean["unchecked"]))
        self.assertEqual(found(self.print_review(picture((800, 1000)), "small")), {("image-resolution", "serious")})
        self.assertEqual(found(self.print_review(picture((3000, 3000)), "square")), {("page-size", "serious")})
        self.assertEqual(found(self.print_review(picture(ink="#d9ddd4"), "pale")), {("overall-contrast", "moderate")})
        with self.assertRaisesRegex(ValueError, "print size"):
            self.print_review(picture(), "unsized", size=None)

    def test_report_states_its_limits_and_scores_nothing(self):
        record = self.print_review(printed("text-contrast"), "limits")
        self.assertFalse(record["acceptance_evidence"] or record["geography_checked"] or record["observed"])
        self.assertIn("coordinates are right", record["unchecked"][0])
        self.assertEqual(list(record["rubric"]["scores"]), ["legibility_and_label_placement"])
        row, = record["findings"]
        self.assertEqual(row["basis"], "measured")
        self.assertEqual(len(row["location"]["boxes"]), 1)
        self.assertTrue((self.folder / "limits" / row["location"]["marked"]).is_file())
        self.assertIn("did not check the geography", (self.folder / "limits/report.html").read_text())
        full = self.print_review(printed(), "full", reader="Visitors", task="Find the ferry")
        self.assertEqual(len(full["rubric"]["scores"]), 9)
        self.assertEqual({s["score"] for s in full["rubric"]["scores"].values()}, {None})

    def test_bad_requests_leave_nothing_behind(self):
        for raw, options, message in ((b"%PDF-1.7 broken", {}, "could not be read"), (b"not a map", {}, "could not be read"),
                                      (printed(), dict(permission=" "), "may use this map"),
                                      (printed(), dict(reader="Visitors"), "or neither"), (printed(), dict(size="big"), "print size")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                self.print_review(raw, **options)
            self.assertFalse((self.folder / "case").exists())
        for address in ("file:///etc/passwd", "ftp://example.com", "http://user:secret@example.com"):
            with self.subTest(address), self.assertRaisesRegex(ValueError, "http or https"):
                review(address, self.folder / "case", permission="Synthetic")


class Boundary(unittest.TestCase):
    def test_reports_stay_in_the_ignored_directory(self):
        self.assertEqual(output_folder(None).parent, (WORKSPACE / "runs").resolve())
        for path in (ROOT / "docs/review", WORKSPACE / "runs", WORKSPACE / "runs/../docs/review"):
            with self.assertRaises(ValueError):
                output_folder(path)
        with patch.object(sys, "argv", ["chart-chandler", "map-review", "missing.pdf", "--permission", "Mine",
                                        "--output", str(ROOT / "docs/review")]), redirect_stderr(StringIO()) as error:
            self.assertEqual(cli.main(), 2)
        self.assertIn("under runs/", error.getvalue())

    def test_factory_and_models_are_separate(self):
        package = ROOT / "services/factory/chart_chandler"
        for path in (*package.glob("runner/*.py"), *package.glob("evaluate/*.py"), *package.glob("agents/*.py")):
            self.assertNotIn("outside", [word for line in path.read_text().splitlines() if "import" in line
                                         for word in line.replace(".", " ").split()], path)
        code = ("import sys, chart_chandler.outside.report\n"
                "print([m for m in sys.modules if m.startswith(('chart_chandler.agents', 'chart_chandler.runner', "
                "'chart_chandler.workflow'))])")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.strip(), "[]")

    def test_small_measurements(self):
        self.assertAlmostEqual(float(contrast([0, 0, 0], [255, 255, 255])), 21)
        self.assertAlmostEqual(float(contrast([119, 119, 119], [255, 255, 255])), 4.48, places=2)
        for first, second in zip(paper_size("420 x 594mm"), paper_size("42x59.4cm"), strict=True):
            self.assertAlmostEqual(first, second)
        self.assertEqual(parse_color("rgba(1, 2, 3, 0.5)"), ([1, 2, 3], .5))
        self.assertEqual(parse_color("#fff"), ([255, 255, 255], 1))
        halo = dict(halo="rgba(255, 255, 255, 0.7)", haloWidth=2, opacity=1)
        self.assertAlmostEqual(_worst([102] * 3, 1, _behind(halo, np.zeros((4, 3)))), 2.72, places=1)
        self.assertIsNone(parse_color("color(display-p3 1 0 0)"))

    def test_neighboring_map_labels_are_kept_apart(self):
        ground = np.full((80, 200, 3), 255, np.uint8)
        ground[:, 100:] = 0
        shot = ground.copy()
        shot[20:40, 20:60], shot[20:40, 120:180] = 0, 255  # black on white beside white on black
        row = dict(box=[0, 0, 100, 40], search=[0, 0, 100, 40], color="#000", opacity=1, at="layer a")
        self.assertEqual(_worst([0] * 3, 1, _label_ground(dict(row), shot, ground)), 21)
        other = dict(row, at="layer b")
        self.assertTrue(_rivals(row, [row, other]))
        for apart in (dict(other, color="#fff"), dict(other, search=[100, 0, 200, 40])):
            self.assertFalse(_rivals(row, [row, apart]))

    def test_keyboard_visit_that_ran_out(self):
        keys = dict(stops=["Link"] * 300, map=False, zoom=False, changed=False)
        for finished, findings, skips in ((True, 1, 0), (False, 0, 1)):
            report = Mock()
            _review_keyboard(report, dict(library="maplibre", keyboard=dict(keys, finished=finished)),
                             dict(where={}))
            self.assertEqual((report.finding.call_count, report.skip.call_count), (findings, skips))


@unittest.skipUnless(os.environ.get("CHART_BROWSER_TESTS") or os.environ.get("CHART_CHANDLER_NATIVE"),
                     "Set CHART_BROWSER_TESTS=1 with Chromium installed")
class WebReview(Folder):
    def test_planted_faults_clean_copy_and_plain_page(self):
        groups = (("text-size", "page-contrast", "attribution", "color-vision", "district", "send", "bare"), ("text-contrast", "keyboard", "errors", "scaled", "names", "phone-credit", "svg", "clear"))
        with website() as (address, requests), ThreadPoolExecutor(2) as pool:
            def run(query):
                return review(address + query, self.folder / (query.replace("?", "-").replace(",", "-") or "clean"),
                              permission="Synthetic")
            first, second, clean, plain = pool.map(run, ["?fault=" + ",".join(groups[0]), "wide?fault=" + ",".join(groups[1]), "", "plain"])
            shrunk = run("?fault=shrunk,field,faded,text-contrast,color-vision")
            scroll = run("scroll")
            with self.assertRaisesRegex(ValueError, "404"):
                run("missing")
        self.assertEqual(clean["findings"], [])
        self.assertEqual(len(clean["facts"]["views"]), 8)
        self.assertTrue(clean["facts"]["dark_mode"])
        self.assertIn("fades or recolors together", " ".join(clean["unchecked"]))
        for group, record in zip(groups, (first, second)):
            self.assertEqual(found(record), {WEB_FAULTS[f] for f in group if f not in ("send", "clear", "bare")})
        self.assertIn("partly transparent layers, which mix with what is under them: ridge, shore", " ".join(second["unchecked"]))
        self.assertIn("Smallest is 8.0 px", reasons(second)["Page text is below 12 px on a desktop screen"])
        self.assertIn("select, input", reasons(second).values())
        self.assertIn("button#menu", reasons(second).values())  # only phones show it
        self.assertIn("Low tide path", " ".join(reasons(second).values()))
        self.assertIn("Map text is below 11 px on a phone screen", reasons(second))  # a 14 px label shrinks with the page
        credit = reasons(second)["A data credit the map's own sources ask for is not shown"]
        self.assertIn("phone", credit)
        self.assertNotIn("desktop", credit)
        self.assertIn("It takes focus", reasons(second)["The map cannot be moved or zoomed from the keyboard"])
        self.assertEqual(found(shrunk), {("text-size", "serious"), ("text-contrast", "serious")})
        sizes = reasons(shrunk)
        self.assertIn("“Harbor”", sizes["Page text is below 12 px on a desktop screen"])
        self.assertIn("Smallest is 7.0 px", sizes["Map text is below 11 px on a desktop screen"])  # drawn at half size
        for words in ("Any beach", "Any town"):
            self.assertIn(words, " ".join(sizes.values()))
        self.assertIn("text that page styles add", " ".join(shrunk["unchecked"]))
        self.assertNotIn("text that page styles add", " ".join(clean["unchecked"]))
        self.assertIn("fades or recolors the whole map", " ".join(shrunk["unchecked"]))  # its planted colors are not judged
        self.assertIn("Text in layer district-name is hard to read against its background", reasons(first))
        for record in (first, second, clean, plain):
            self.assertIn("coordinates are right", record["unchecked"][0])
        self.assertNotIn("POST", [method for method, _ in requests])
        self.assertIn("held back", " ".join(first["unchecked"]))

        # Arrow keys scroll this page and leave its map alone. Its 4 px words are transparent.
        self.assertEqual(found(scroll), {("keyboard", "serious")})
        self.assertIn("It takes focus", reasons(scroll)["The map cannot be moved or zoomed from the keyboard"])

        for size in ("desktop", "phone"):  # the picture waits for the slow tile
            with Image.open(self.folder / f"scroll/{size}-in.png") as picture:
                colors = {color for _, color in picture.convert("RGB").getcolors(1 << 24)}
            self.assertTrue((122, 59, 143) in colors, size)

        # This page never sets a phone viewport, so the browser shrinks its 14 px label to about 6 px.
        self.assertEqual(found(plain), {("attribution", "moderate"), ("text-size", "serious")})
        self.assertIn("style could not be read", " ".join(plain["unchecked"]))
        self.assertIn("works from the keyboard", " ".join(plain["unchecked"]))
        page = (self.folder / "plain/report.html").read_text()
        self.assertNotIn("<script", page)
        self.assertEqual(json.loads((self.folder / "plain/review.json").read_bytes()), plain)

    def test_other_map_libraries(self):
        size, contrast = ("text-size", "serious"), ("text-contrast", "serious")
        attribution, colors, keyboard = ("attribution", "serious"), ("color-vision", "moderate"), ("keyboard", "serious")
        cases = {
            "openlayers": set(),
            "openlayers?fault=text-size,color-vision,attribution,fade,marker": {size, contrast, attribution, colors, ("keyboard", "moderate")},
            "openlayers?fault=text-contrast,keyboard,clear,picture": {contrast, keyboard, colors},
            "google": set(), "google?fault=marker,color-vision,keyboard": {size, colors, keyboard},
            "?fault=imports,color-vision": set(),
        }
        with website() as (address, _), ThreadPoolExecutor(3) as pool:
            records = dict(zip(cases, pool.map(lambda case: review(address + case, self.folder / str(list(cases).index(case)),
                                                                   permission="Synthetic"), cases)))
        for case, expected in cases.items():
            with self.subTest(case):
                self.assertEqual(found(records[case]), expected)
        opened, faulty, pale, google, marked, imported = records.values()
        unchecked = {name: " ".join(record["unchecked"]) for name, record in zip(
            ("opened", "pale", "google", "imported"), (opened, pale, google, imported))}

        self.assertEqual(opened["facts"]["library"], "OpenLayers")
        self.assertEqual([v.split("zoom ")[1] for v in opened["facts"]["views"]], ["12.0", "10.0", "14.0"] * 2)
        evidence = reasons(faulty)
        small = evidence["Map text is below 11 px on a desktop screen"]
        self.assertIn("Smallest is 8.0 px", small)
        self.assertIn("” and 1 more.", small)  # the path name, drawn letter by letter along its line, counts once
        self.assertNotIn("Crowded out", small)  # OpenLayers left this 5 px label off the map
        self.assertNotIn("Switched off", small)
        self.assertNotIn("Trimmed", small)
        weak = "Text in the map's own labels is hard to read against its background"
        self.assertIn("Old pier", evidence[weak])  # its layer is faded
        self.assertNotIn("Ferry", evidence[weak])
        self.assertIn("Gull Point", reasons(pale)[weak])
        self.assertNotIn("Long shore path", reasons(pale)[weak])
        self.assertIn("div.pin", evidence["1 clickable marker cannot be reached from the keyboard"])
        self.assertIn("mix with what is under them: town", unchecked["pale"])
        self.assertIn("signs (pictures)", unchecked["pale"])
        self.assertIn("own drawing (custom drawing)", unchecked["pale"])
        pairs = reasons(pale)["Line colors that some readers cannot tell apart"]
        self.assertIn("#000000 and #2c0000", pairs)  # OpenLayers draws a line black when its style gives no color
        self.assertIn("washed (recolored by the page)", unchecked["pale"])
        self.assertNotIn("#808000", pairs)
        self.assertIn("#808000 and #c8553d", reasons(pale)["Point outline colors that some readers cannot tell apart"])
        self.assertNotIn("#7f8a1f", pairs)  # only in a style that draws itself
        self.assertRegex(unchecked["pale"], r"layer \d+ from 127\.0\.0\.1:\d+")  # picture tiles, in a layer with no name
        self.assertNotIn("cannot read", unchecked["opened"])  # the two layers cut off by their own limits are left out

        self.assertEqual(google["facts"]["library"], "Google Maps")
        self.assertIn("Google's own map", unchecked["google"])
        self.assertIn("Google's own buttons and credit", unchecked["google"])  # its 10 px credit is not the page's to change
        self.assertIn("shapes added by the page", unchecked["google"])
        self.assertIn("“Ferry”", reasons(marked)["Page text is below 12 px on a desktop screen"])
        self.assertIn("imported style basemap", unchecked["imported"])
        self.assertIn("Its lighting changes", unchecked["imported"])


if __name__ == "__main__":
    unittest.main()
