"""Run both painters with their original preparation, labeling and raster calls disabled."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from chart_chandler.contracts import ROOT, digest
from chart_chandler.data.atlas import read
from chart_chandler.design import atlas as original
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.pilot_schedule import STAGES
from chart_chandler.renderers import atlas
from chart_chandler.renderers.print import poppler, press, vector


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

    @skipUnless(poppler._BINARY.exists() and (atlas.FONT_DIR / "Trebuchet MS Bold.ttf").is_file(),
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
