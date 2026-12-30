"""A6 controls for ink, coordinate conventions and actual fault replacement."""
from io import BytesIO
from unittest import TestCase

from reportlab.pdfgen.canvas import Canvas

from chart_chandler.evaluate import pdf, registry


class MarkTests(TestCase):
    def test_opacity_and_text_modes_survive_nested_graphics_state(self):
        buffer = BytesIO()
        sheet = Canvas(buffer, pagesize=(450, 666))
        sheet.saveState()
        sheet.translate(20, 30)
        sheet.setStrokeAlpha(0)
        sheet.line(40, 400, 240, 400)
        sheet.setFillAlpha(0)
        sheet.drawString(40, 400, "Transparent")
        sheet.saveState()
        sheet.setStrokeAlpha(.5)
        sheet.line(40, 395, 240, 395)
        sheet.restoreState()
        sheet.line(40, 390, 240, 390)
        sheet.restoreState()
        sheet.line(40, 380, 240, 380)
        sheet.drawString(40, 360, "Visible")
        hidden = sheet.beginText(40, 340)
        hidden.setTextRenderMode(3)
        hidden.textOut("Unpainted")
        sheet.drawText(hidden)
        sheet.save()
        with pdf.open(stream=buffer.getvalue()) as book:
            page, = book
            self.assertEqual(page.get_text(), "Visible")
            marks = page.get_drawings()
            self.assertEqual([m["stroke_opacity"] for m in marks], [0, .5, 0, 1])
            self.assertEqual(marks[0]["rect"], (60, 236, 260, 236))
            self.assertEqual(marks[-1]["rect"], (40, 286, 240, 286))

    def test_scale_mutation_removes_old_text_only_on_target_page(self):
        buffer = BytesIO()
        sheet = Canvas(buffer, pagesize=(450, 666))
        for _ in range(2):
            sheet.drawString(63, 60, "500 m")
            sheet.drawString(159, 60, "1:20,000")
            sheet.showPage()
        sheet.save()
        changed = registry._alter(buffer.getvalue(), 2, "false-scale")
        with pdf.open(stream=changed) as book:
            self.assertEqual(book[0].get_text().splitlines(), ["500 m", "1:20,000"])
            self.assertEqual(book[1].get_text().splitlines(), ["500 m", "1:30,000"])

    def test_pdfium_size_and_crop_follow_the_physical_page(self):
        buffer = BytesIO()
        sheet = Canvas(buffer, pagesize=(450, 666))
        sheet.setFillColorRGB(1, 0, 0)
        sheet.rect(72, 522, 72, 72, stroke=0, fill=1)
        sheet.save()
        with pdf.open(stream=buffer.getvalue()) as book:
            page, = book
            full = page.get_pixmap(dpi=300)
            self.assertEqual((full.width, full.height), (1875, 2775))
            self.assertEqual(full.pixel(299, 450), (255, 255, 255))
            self.assertEqual(full.pixel(300, 450), (255, 0, 0))
            crop = page.get_pixmap(dpi=300, clip=(72, 72, 144, 144))
            self.assertEqual((crop.width, crop.height), (300, 300))
            self.assertEqual(crop.samples, bytes([255, 0, 0]) * 300 * 300)
