"""ADR-027. Check the delivered public trials against the independent font pins."""
from base64 import b64decode
from hashlib import sha256
import os
from pathlib import Path
import re
import unittest

from pypdf import PdfReader
from pypdf.generic import NameObject
from reportlab.pdfbase.ttfonts import TTFontFile

from chart_chandler.contracts import ROOT
from chart_chandler.evaluate.atlas import read
from chart_chandler.evaluate.briefs import verify_group


# From the bundled Liberation 2.1.5 inventory, independent of the renderer's table.
LABEL = "LiberationSans-Bold"
PINS = {
    LABEL: "3973aa5054fb467dd5627245d3dc82e37bf16fe075756156a570455871351582",
    "LiberationSans-Regular": "4659bc0c58c5028dd488ec928d41d9265db43d9b669fc14ca8b0832daca7b144",
    "LiberationSerif-Regular": "705903ae1382f0150f115d6f10a30f5b2f3d6ade649c474afe6366c39174fb65",
}
FOLDER = ROOT / "assets/fonts/liberation"


def face(font):
    # PDF PostScript names omit the Regular suffix and carry a subset prefix.
    name = font["/BaseFont"].split("+")[-1]
    return name if name == LABEL else name + "-Regular"


class AtlasPortability(unittest.TestCase):
    def test_distributed_typefaces(self):
        for name, pin in PINS.items():
            self.assertEqual(sha256((FOLDER / f"{name}.ttf").read_bytes()).hexdigest(), pin, name)

    def check_web(self, html):
        encoded, = re.findall(r"data:font/ttf;base64,([a-zA-Z0-9+/=]+)", html)
        self.assertEqual(sha256(b64decode(encoded, validate=True)).hexdigest(), PINS[LABEL])
        # Keep the embedded TTF out of assertion diagnostics.
        css = html.split("<style>", 1)[1].split("</style>", 1)[0].replace(encoded, "")
        self.assertRegex(css, r'@font-face\s*\{[^}]*font-family:\s*"Chart Label"[^}]*data:font/ttf;')
        self.assertRegex(css, r'\.stop-label\s*\{[^}]*font:\s*bold [^,}]*"Chart Label"')

    def check_subset(self, font):
        # A subset cannot hash to the full file. Rebuild the exact glyph sequence
        # from the delivered PDF's one-byte ToUnicode map and the pinned TTF.
        cmap = font["/ToUnicode"].get_data()
        pairs = re.findall(rb"^<([0-9A-F]{2})>\s+<([0-9A-F]{4})>$", cmap, re.M)
        self.assertEqual([int(i, 16) for i, _ in pairs], list(range(font["/LastChar"] + 1)))
        source = TTFontFile(str(FOLDER / f"{face(font)}.ttf"))
        expected = source.makeSubset([int(code, 16) for _, code in pairs])
        actual = font["/FontDescriptor"]["/FontFile2"].get_data()
        self.assertEqual(sha256(actual).digest(), sha256(expected).digest(), face(font))

    def check_print(self, render):
        plan = read(render, "atlas.json")
        names = {f["id"]: f["name"] for f in plan["features"]}
        for page, sheet in zip(PdfReader(render / "atlas.pdf").pages, plan["pages"], strict=True):
            labels = set()

            def inspect(text, cm, tm, font, size):
                if text.strip() and face(font) == LABEL:
                    labels.add(text.strip())

            page.extract_text(visitor_text=inspect)
            self.assertTrue({names[stop] for stop in sheet["stops"]} <= labels)
            fonts = [ref.get_object() for ref in page["/Resources"]["/Font"].values()]
            self.assertCountEqual(map(face, fonts), PINS.keys())
            for font in fonts:
                self.check_subset(font)

    @unittest.skipUnless(os.getenv("CHART_ATLAS_TRIAL_RUNS"), "Needs completed public atlas trials")
    def test_clean_and_recovered_atlases(self):
        root = Path(os.environ["CHART_ATLAS_TRIAL_RUNS"])
        jobs = read(root, "jobs.json")
        verified = verify_group(root, jobs)
        for row in jobs:
            medium = row["medium"]
            with self.subTest(case=row["case"], medium=medium, recovered=row["interrupted"]):
                stages = verified[row["job"]]
                render = stages["render"]
                manifest = read(stages["candidate"], "candidate-manifest.json")
                self.assertEqual(read(render, "run.json")["versions"]["fonts"], "liberation-2.1.5")
                pins = [(f["id"], f["revision"]) for f in manifest["fonts"] if f["revision"].startswith("sha256:")]
                expected = PINS if medium == "print" else [LABEL]
                self.assertCountEqual(pins, [(name, "sha256:" + PINS[name]) for name in expected])
                if medium == "print":
                    self.check_print(render)
                else:
                    self.check_web((render / "index.html").read_text())

        # Replace only the embedded font stream in memory. Trusting its original
        # name, manifest or character map would let this substitution pass.
        sample = next(row["job"] for row in jobs if row["medium"] == "print")
        page = PdfReader(verified[sample]["render"] / "atlas.pdf").pages[0]
        fonts = {face(f.get_object()): f.get_object() for f in page["/Resources"]["/Font"].values()}
        regular = fonts["LiberationSans-Regular"]["/FontDescriptor"]
        fonts[LABEL]["/FontDescriptor"][NameObject("/FontFile2")] = regular["/FontFile2"]
        with self.assertRaisesRegex(AssertionError, LABEL):
            self.check_subset(fonts[LABEL])
