"""Neutral print imprints are an explicit, reproducible property of the request."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pypdf import PdfReader

from chart_chandler.contracts import ROOT, digest, validator
from chart_chandler.data.atlas import CATALOG, PILOT_CATALOG, PLANNED_CATALOG, read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.renderers.atlas import render_atlas


def request(slug, **options):
    return dict(geography={"source": slug}, purpose="Read station names in route order",
                audience="Students", needs=["orientation"], page_budget=1, **options)


class NeutralPrintTests(TestCase):
    def test_planned_sources_are_scoped_and_pinned(self):
        source = validator("intake/requirements").schema["properties"]["geography"]["oneOf"][0]
        self.assertCountEqual(source["properties"]["source"]["enum"], PLANNED_CATALOG)
        self.assertTrue(CATALOG.keys().isdisjoint(PILOT_CATALOG))
        for slug in PILOT_CATALOG:
            self.assertTrue(read(slug, ROOT))
            for medium in ("both", "web"):
                self.assertEqual(propose(request(slug, medium=medium))["status"], "needs_input")
        for extra in (dict(medium="web", imprint="neutral"), dict(imprint="unknown")):
            self.assertEqual(propose(request("copper-vale", **extra))["status"], "needs_input")

    def test_imprint_changes_the_bound_specification(self):
        ordinary, = drafts(propose(request("copper-vale")))
        neutral, = drafts(propose(request("copper-vale", imprint="neutral")))
        self.assertNotEqual(digest(ordinary), digest(neutral))
        self.assertEqual(resolve(neutral)["answers"]["imprint"], "neutral")
        mixed = deepcopy(ordinary)
        mixed["restrictions"] = neutral["restrictions"]
        with self.assertRaises(ValueError):
            resolve(mixed)

    def test_neutral_header_and_metadata_preserve_the_print_frame(self):
        from PIL import Image
        frames = []
        for options in ({}, {"imprint": "neutral"}):
            spec, = drafts(propose(request("copper-vale", **options)))
            atlas = plan_for(spec, json.loads(read("copper-vale", ROOT)))
            folder = Path(self.enterContext(TemporaryDirectory()))
            render_atlas(spec, atlas, folder, repair={"placement": "leaders"})
            doc = PdfReader(folder / "atlas.pdf")
            self.assertEqual("CHART CHANDLER" in doc.pages[0].extract_text(), not options)
            self.assertEqual(doc.metadata.author, "" if options else "Chart Chandler")
            with Image.open(folder / "page-01.png") as image:
                frames.append(image.crop((0, 220, image.width, image.height)).tobytes())
        self.assertEqual(*frames)
