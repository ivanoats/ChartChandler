"""ADR-023 migration checks independent of any installed GIS application."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import ImageChops
from reportlab.pdfgen.canvas import Canvas

from chart_chandler.contracts import digest, validator
from chart_chandler.data.atlas import draft
from chart_chandler.pdf_support import raster
from chart_chandler.workflow import Factory


class MigrationTests(TestCase):
    def test_portrait_and_landscape_physical_raster_sizes_and_clips(self):
        output = BytesIO()
        canvas = Canvas(output, invariant=True)
        for size in ((450, 666), (666, 540)):
            canvas.setPageSize(size)
            canvas.setFillColorRGB(.2, .7, .35)
            canvas.circle(100, size[1]-130, 21, stroke=0, fill=1)
            canvas.showPage()
        canvas.save()
        for i, expected in enumerate(((1875, 2775), (2775, 2250))):
            full = raster(output.getvalue(), i, 300)
            self.assertEqual(full.size, expected)
            detail = raster(output.getvalue(), i, 300, clip=(72, 72, 144, 216))
            self.assertEqual(detail.size, (300, 600))
            self.assertNotEqual(detail.getextrema()[0][0], 255)
            self.assertIsNone(ImageChops.difference(detail, full.crop((300, 300, 600, 900))).getbbox())

    def test_unbound_approval_and_legacy_jobs_cannot_run(self):
        factory = Factory(Path(self.enterContext(TemporaryDirectory())))
        spec = draft("juniper-wash", "print")
        entry = factory.store.create(spec)
        approval = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE")
        old_job = factory.jobs.enqueue(spec, approval, version="factory-0.2.0")
        before = factory.jobs.events(old_job)
        with self.assertRaisesRegex(ValueError, "Incompatible worker"):
            factory.work(old_job)
        self.assertEqual(factory.jobs.events(old_job), before)
        with factory.store.connect() as db:
            db.execute("DELETE FROM approval_contracts")
        self.assertEqual(factory.authority.load(approval["id"]), approval)
        with self.assertRaisesRegex(ValueError, "Approval no longer valid"):
            factory.enqueue(approval["id"])
        fresh = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE")
        self.assertTrue(factory.enqueue(fresh["id"]))

    def test_new_profile_identifies_actual_renderer(self):
        fields = validator("v0.3-atlas/candidate-manifest").schema["properties"]
        self.assertEqual(fields["contract_profile"]["const"], "atlas-2")
        self.assertEqual(fields["adapter"]["enum"], ["reportlab", "svg", "press"])
        frozen = validator("v0.3/candidate-manifest").schema["properties"]
        self.assertEqual(frozen["adapter"]["enum"], ["pyqgis", "maplibre"])
