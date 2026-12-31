"""Print producer regressions. A6 checks delivered artwork independently."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from PIL import Image
from pypdf import PdfReader

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers.atlas import FONT_DIR, render_atlas
from chart_chandler.renderers.print.editions import EDITIONS, font_names


def overview():
    spec, = drafts(propose(dict(geography={"source": "reed-fen"}, audience="Field students",
                                purpose="Locate selected stops and compare their positions.",
                                imprint="neutral", page_budget=1, needs=["paper", "woodland"])))
    return spec, plan_for(spec, json.loads(read("reed-fen", ROOT)))


class EditionTests(TestCase):
    def test_unknown_or_non_neutral_treatments_stop_before_rendering(self):
        spec, atlas = overview()
        for medium, imprint, edition in (
            ("web", "neutral", "alpine"), ("print", None, "classic"),
            ("print", "neutral", "unknown"), ("print", "neutral", None),
        ):
            with self.subTest(edition=edition, medium=medium), TemporaryDirectory() as folder:
                atlas["proposal"]["answers"].update(imprint=imprint, edition=edition)
                with self.assertRaises(ValueError):
                    render_atlas(dict(spec, medium=medium), atlas, Path(folder))
                self.assertEqual(list(Path(folder).iterdir()), [])

    def test_closed_typeface_registry(self):
        self.assertEqual(set(EDITIONS), {"field", "classic", "transit", "alpine"})
        self.assertEqual(len({font_names(key)["Strong"] for key in EDITIONS}), 4)
        self.assertEqual(font_names(), {"Title": "Georgia", "Sans": "Arial", "Strong": "Arial Bold"})

    @skipUnless((FONT_DIR / "Arial Bold.ttf").is_file(), "macOS atlas typefaces")
    def test_map_interiors_vary_with_palette_geography_and_placement_policy_fixed(self):
        spec, atlas = overview()
        hashes, texts = {}, {}
        for edition in [*EDITIONS, "field"]:
            with self.subTest(edition=edition), TemporaryDirectory() as folder:
                atlas["proposal"]["answers"]["edition"] = edition
                before = deepcopy((spec, atlas))
                render_atlas(spec, atlas, Path(folder), repair={"placement": "leaders"})
                self.assertEqual((spec, atlas), before)
                pdf = PdfReader(Path(folder, "atlas.pdf"))
                self.assertEqual(len(pdf.pages), 1)
                self.assertFalse(pdf.metadata.author)
                texts[edition] = " ".join(pdf.pages[0].extract_text().split())
                # Ignore the furniture and six points inside each neatline.
                with Image.open(Path(folder, "page-01.png")) as png:
                    interior = png.crop(tuple(round(pt * 300 / 72) for pt in (69, 98, 597, 428)))
                    fingerprint = sha256(interior.tobytes()).digest()
                self.assertEqual(hashes.setdefault(edition, fingerprint), fingerprint)
        self.assertEqual(len(set(texts.values())), 1)
        self.assertEqual(len(set(hashes.values())), 4)
