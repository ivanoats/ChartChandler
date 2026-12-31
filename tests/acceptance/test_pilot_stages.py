"""A6 adversarial controls for approved stage choices, evidence and delivered pixels."""
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from PIL import Image

from chart_chandler import pdf_fixtures
from chart_chandler.contracts import canonical, digest
from chart_chandler.evaluate import atlas, pdf, print_stages
from chart_chandler.evaluate.pending import pending_report
from tests.acceptance.test_planned_atlas import fixture, STAMP


STAGES = dict(preparation="survey", lettering="compositor", rasterizer="poppler")
REQUEST = dict(imprint="neutral", edition="classic", composition="folio",
               inks="standard", symbols="diamond", pipeline="reportlab", **STAGES)
TOOLS = dict(pdftoppm="26.12.0", pdftoppm_sha256=print_stages.BINARY, **STAGES)


def sample(answers):
    spec, candidate, original = fixture()
    binding = json.loads(spec["restrictions"][-1])
    binding["answers"].update(answers)
    key = digest(binding["answers"])
    binding["answers_sha256"] = key
    spec["id"] = f"planned-{key}-print"
    spec["restrictions"][-1] = canonical(binding).decode()
    candidate.update(adapter="reportlab", approved_spec_hash=digest(spec))
    return spec, candidate, original


class StageChecks(TestCase):
    def test_missing_or_substituted_choices(self):
        for k in (*STAGES, "composition", "edition", "pipeline", "inks", "symbols"):
            with self.subTest(missing=k), self.assertRaisesRegex(ValueError, "Incomplete"):
                print_stages.check_request({key: v for key, v in REQUEST.items() if key != k})
        for k in STAGES:
            with self.subTest(unknown=k), self.assertRaisesRegex(ValueError, "Incomplete"):
                print_stages.check_request(REQUEST | {k: "unregistered"})
        with self.assertRaisesRegex(ValueError, "Unrequested"):
            print_stages.check_versions({}, TOOLS)

    def test_candidate_wrong_stage_or_raster_tool(self):
        spec, candidate, original = sample(REQUEST)

        def submit(tools):
            candidate["tools"] = [dict(id=k, revision=v) for k, v in tools.items()]
            pending_report(spec, candidate, original, created_at=STAMP)

        submit(TOOLS)
        for k in TOOLS:
            with self.subTest(removed=k), self.assertRaises(ValueError):
                submit({key: v for key, v in TOOLS.items() if key != k})
        for change in (dict(preparation="atlas"), dict(lettering="classic"), dict(rasterizer="pdfium"),
                       dict(pdftoppm="0.1"), dict(pdftoppm_sha256="a"*64), dict(pyproj=version("pyproj")),
                       dict(pypdfium2=version("pypdfium2"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                submit(TOOLS | change)

    def test_pdfium_and_projected_path_require_distinct_dependencies(self):
        stages = dict(preparation="atlas", lettering="classic", rasterizer="pdfium")
        tools = dict(pyproj=version("pyproj"), pypdfium2=version("pypdfium2"), **stages)
        print_stages.check_versions(REQUEST | stages, tools)
        for change in (dict(pyproj="?"), dict(pypdfium2="?"), dict(pdftoppm="26.12.0"),
                       dict(pdftoppm_sha256=print_stages.BINARY)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                print_stages.check_versions(REQUEST | stages, tools | change)

    @skipUnless(print_stages.POPPLER.is_file(), "Requires local pdftoppm")
    def test_poppler_decoded_proof_rejects_changed_pixel_and_pdfium_substitution(self):
        spec, _, _ = sample(REQUEST)
        root = Path(self.enterContext(TemporaryDirectory()))
        with pdf_fixtures.open() as fixture_pdf:
            page = fixture_pdf.new_page(666, 540)
            page.draw_circle((150, 120), 40)
            page.insert_text((63, 42), "Registration control")
            fixture_pdf.save(root/"atlas.pdf")
        path = root/"page-01.png"
        with pdf.open(root/"atlas.pdf") as document:
            proof = print_stages.poppler_samples(document[0], 300, (2775, 2250))
            alternate = document[0].get_pixmap(dpi=300)
        image = Image.frombytes("RGB", (2775, 2250), proof)
        image.save(path, dpi=(300, 300))
        atlas.rasters(root, spec["print"], spec)
        with patch.object(print_stages, "BINARY", "0"*64), self.assertRaisesRegex(ValueError, "executable"):
            atlas.rasters(root, spec["print"], spec)
        image.putpixel((20, 20), (0, 0, 0))
        image.save(path, dpi=(300, 300))
        with self.assertRaisesRegex(ValueError, "differs"):
            atlas.rasters(root, spec["print"], spec)
        alternate.save(path)
        with self.assertRaisesRegex(ValueError, "differs"):
            atlas.rasters(root, spec["print"], spec)
