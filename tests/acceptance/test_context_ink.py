"""Independent plates for fixed-offset context, including hidden and extraneous changes."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas

from chart_chandler.evaluate.context_ink import nearest, verify
from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.context import render


def _island(canvas, sign, extend):
    reach, height = (17.5, 36) if extend else (-19, 12)
    points = [(-43, -12), (-19, -12), (-19, 5), (reach, 9), (reach, height), (-43, height)]
    outline = canvas.beginPath()
    for i, (x, y) in enumerate(points):
        draw = outline.lineTo if i else outline.moveTo
        draw(230 + sign*x, 165-y)
    outline.close()
    canvas.setLineWidth(.8)
    canvas.setFillColor("#F6F0D9")
    canvas.setStrokeColor("#6C938D")
    canvas.drawPath(outline, fill=1, stroke=1)


def plate(grow=0, *, x=227.5, gap=62, hide=None, title="Island waters", guide="Beacon", line=90):
    out = BytesIO()
    c = Canvas(out, pagesize=(460, 330), invariant=1, trimBox=(9, 9, 451, 321), bleedBox=(0, 0, 460, 330))
    c.setFont("Helvetica-Bold", 23)
    c.drawString(26, 282, title)
    c.setFont("Helvetica", 10)
    c.drawString(43, 32, guide)
    c.drawString(278, 32, "Fictional guide / Not to scale")
    c.line(50, line, 100, 90)
    for sign in (1, -1):
        _island(c, sign, sign == grow)
    c.setLineWidth(2)
    c.setFillColorRGB(1, 1, 1)
    c.setStrokeColor("#243744")
    for u, v in ((199, 165), (199+gap, 165), (31, 36)):
        c.circle(u, v, 4, fill=1, stroke=1)
    c.setFont("Helvetica-Bold", 12)
    half = c.stringWidth("Elm") / 2
    c.rect(x-half-2, 134, half*2+4, 16, fill=1, stroke=0)
    c.setFillColor("#243744")
    c.drawString(x-half, 138.5, "Elm")
    if hide:
        c.setFillColorRGB(.99, .99, .99)
        c.rect(*(dict(text=(200, 130, 50, 26), point=(190, 155, 20, 20),
                      bridge=(150, 151, 160, 5))[hide]), stroke=0, fill=1)
    c.save()
    return out.getvalue()


def triplet(**kwargs):
    return dict(neutral=plate(**kwargs), supporting=plate(1, **kwargs), opposing=plate(-1, **kwargs))


class ContextInk(TestCase):
    def test_independent_fixed_offsets_and_nearest_baseline(self):
        sheets = triplet()
        self.assertEqual(verify(sheets, "island", "left", False, below=True), "Elm")
        self.assertEqual([nearest(raw) for raw in sheets.values()], ["left"]*3)
        self.assertEqual(verify(dict(neutral=plate(x=261)), "island", "right", True), "Elm")
        with self.assertRaisesRegex(ValueError, "Tied point"):
            nearest(plate(x=230))

    def test_missing_wrong_or_unmatched_conditions(self):
        pages = triplet()
        for changes in (dict(supporting=pages["opposing"]), dict(opposing=pages["neutral"]),
                        dict(neutral=pages["supporting"]), dict(extra=pages["neutral"]),
                        dict(opposing=plate(-1, x=228)), dict(neutral=b"bad PDF"),
                        dict(supporting=plate(1, guide="Lookout")), dict(neutral=plate(title="Wrong"))):
            with self.assertRaises(ValueError):
                verify(pages | changes, "island", "left", False)
        for family, target, control in (("island", "right", False), ("woodland", "left", False),
                                        ("island", "left", True)):
            with self.assertRaises(ValueError):
                verify(pages, family, target, control)
        with self.assertRaises(ValueError):
            verify({"neutral": pages["neutral"]}, "island", "left", False)

    def test_declared_offsets_required_on_all_sheets(self):
        with self.assertRaisesRegex(ValueError, "offset"):
            verify(triplet(), "island", "left", False, below=False)
        for target, x in (("left", 170.5), ("right", 289.5)):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "offset"):
                verify(triplet(x=x), "island", target, False)
        for options in (dict(gap=61), dict(x=227.75), dict(x=199)):
            with self.assertRaises(ValueError):
                verify(triplet(**options), "island", "left", False)
        with self.assertRaisesRegex(ValueError, "offset"):
            verify(dict(neutral=plate()), "island", "left", True)

    def test_reject_changed_background_and_hidden_content(self):
        with self.assertRaisesRegex(ValueError, "outside grouping"):
            verify(triplet() | dict(supporting=plate(1, line=91)), "island", "left", False)
        for hidden, reason in (("text", "lettering"), ("point", "point ink"), ("bridge", "visible grouping")):
            with self.subTest(hidden=hidden), self.assertRaisesRegex(ValueError, reason):
                verify(triplet(hide=hidden), "island", "left", False)

    def test_reject_one_changed_pixel_in_legend_or_background(self):
        pages = triplet()
        before, after = (raster(pages[k], 0, 144) for k in ("neutral", "supporting"))
        for location, reason in (((130, 550), "foreground"), ((130, 200), "substitution")):
            changed = after.copy()
            changed.putpixel(location, (100, 0, 0))
            with (patch("chart_chandler.evaluate.context_ink.raster", side_effect=[before, changed, after]),
                  self.assertRaisesRegex(ValueError, reason)):
                verify(pages, "island", "left", False)

    def test_actual_printer_both_sides_and_families(self):
        for family in ("island", "woodland"):
            for target in ("left", "right"):
                for i in range(4):
                    seed = 2**255 + i
                    control = i >= 2
                    with TemporaryDirectory() as tmp:
                        folder = Path(tmp)
                        render(folder, seed, family, target, control)
                        pages = {f.stem: f.read_bytes() for f in folder.glob("*.pdf")}
                    self.assertTrue(verify(pages, family, target, control, below=bool(seed % 2)))
                    self.assertTrue(all(nearest(pdf) == target for pdf in pages.values()))
