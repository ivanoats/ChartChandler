"""Adversarial checks for print judgments, including a separate six-point plate."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas

from chart_chandler.evaluate.judgment_ink import detect, family, names, side, verify
from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.judgment import render_pair


def plate(shift=0, *, muted=(), title="City line", hide=None, line=200):
    buf = BytesIO()
    c = Canvas(buf, pagesize=(620, 440), invariant=1)
    c.setFont("Helvetica-Bold", 23)
    c.drawString(30, 400, title)
    c.line(80, line, 530, 200)
    dark = "#243744"
    for i, (name, x) in enumerate(zip(("Ash", "Oak", "West", "Hill", "Dune", "Elm"),
                                      (80, 148, 250, 340, 440, 530), strict=True)):
        c.setStrokeColor(dark)
        c.setFillColorRGB(1, 1, 1)
        c.setLineWidth(2)
        c.circle(x, 200, 4, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 12)
        width = c.stringWidth(name)
        left = (x + shift if i == 0 else x) - width/2
        c.rect(left-2, 208, width+4, 16, stroke=0, fill=1)
        c.setFillColor("#869597" if name in muted else dark)
        c.drawString(left, 212.5, name)
    if hide:
        c.setFillColorRGB(.99, .99, .99)
        c.rect(0, 207 if hide == "text" else 194, 620, 18 if hide == "text" else 12, stroke=0, fill=1)
    c.save()
    return buf.getvalue()


class JudgmentInk(TestCase):
    def test_independent_plate(self):
        control = plate()
        self.assertEqual(detect(control), [])
        self.assertEqual(names(control), ["Ash", "Dune", "Elm", "Hill", "Oak", "West"])
        self.assertEqual(verify(control, plate(32), "association"), "Ash")
        self.assertEqual(verify(control, plate(muted=["Elm"]), "contrast"), "Elm")
        with self.assertRaisesRegex(ValueError, "No altered name"):
            side(control)

    def test_refuse_uncertain_or_multiple_changes(self):
        for changed in (plate(), plate(20), plate(34), plate(36), plate(32, muted=["Ash"]),
                        plate(32, muted=["Oak"]), plate(32, line=205), plate(32, title="City"),
                        plate(32, title="Ridge trail"), b"truncated"):
            with self.assertRaises(ValueError):
                verify(plate(), changed, "association")
        with self.assertRaisesRegex(ValueError, "ink change"):
            verify(plate(), plate(muted=["Ash"], line=210), "contrast")
        with self.assertRaises(ValueError):
            verify(plate(32), plate(muted=["Oak"]), "contrast")
        with self.assertRaises(ValueError):
            verify(plate(), plate(32), "contrast")

    def test_invisible_evidence_in_both_twins(self):
        for mask, reason in (("text", "visible lettering"), ("point", "Hidden point")):
            with self.subTest(mask=mask), self.assertRaisesRegex(ValueError, reason):
                verify(plate(hide=mask), plate(32, hide=mask), "association")

    def test_unchanged_pixels_and_changed_legend_fail(self):
        control, changed = plate(), plate(32)
        original, after = (raster(pdf, 0, 144) for pdf in (control, changed))
        after.putpixel((60, 838), (50, 50, 50))
        for pixels, reason in ((original, "visible lettering"), (after, "outside name")):
            with (patch("chart_chandler.evaluate.judgment_ink.raster", side_effect=[original, pixels]),
                  self.assertRaisesRegex(ValueError, reason)):
                verify(control, changed, "association")

    def test_each_print_family_and_side(self):
        with TemporaryDirectory() as folder:
            for seed in range(6):
                for kind in ("association", "contrast"):
                    with self.subTest(seed=seed, kind=kind):
                        root = Path(folder) / f"{seed}-{kind}"
                        root.mkdir()
                        render_pair(root, seed, kind)
                        clean, altered = [(root / f"{name}.pdf").read_bytes() for name in ("clean", "altered")]
                        self.assertEqual(family(clean), ("transit", "ferry", "hike")[seed % 3])
                        self.assertEqual(side(altered), "left" if seed < 3 else "right")
                        self.assertEqual(detect(clean), [])
                        target = verify(clean, altered, kind)
                        self.assertIn(target, names(clean))
                        self.assertEqual(detect(altered), [(target, kind)])
