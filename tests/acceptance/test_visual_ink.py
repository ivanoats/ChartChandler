"""Independent synthetic controls for the stop and route screen."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas

from chart_chandler.evaluate.visual_ink import detect, names, verify
from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.visual_challenge import render_pair


STRONG = ((.75, .17, .13), 2.5)
FAINT = ((.65, .54, .49), .85)


def plate(shift=0, *, route=STRONG, key=None, mark=False, stream=470):
    buf = BytesIO()
    c = Canvas(buf, pagesize=(620, 449), invariant=1)
    c.rect(30, 61, 560, 310)

    def stroke(style, *line):
        rgb, width = style
        c.setStrokeColorRGB(*rgb)
        c.setLineWidth(width)
        c.line(*line)

    for x, style, path in ((153, ((.54, .39, .28), 1.5), (30, 95, 590, 95)),
                           (233, ((.12, .46, .68), 1.1), (stream, 62, stream, 360))):
        stroke(style, *path)
        stroke(style, x, 35, x+24, 35)
    stroke(route, 80, 200, 424, 200)
    stroke(key or route, 30, 35, 54, 35)
    c.setFillColorRGB(.65, .83, .9)
    lake = c.beginPath()
    lake.moveTo(455, 300)
    lake.lineTo(495, 300)
    lake.lineTo(470, 335)
    lake.close()
    c.drawPath(lake, stroke=0, fill=1)
    for i, name in enumerate(("West", "Ash", "Oak", "Hill", "Dune")):
        x = 80 + 86*i
        c.setFillColorRGB(.1, .2, .3)
        c.circle(x, 200, 4, stroke=0, fill=1)
        if i == 1:
            x += shift
        c.setFillColorRGB(1, 1, 1)
        c.setFont("Helvetica-Bold", 11)
        width = c.stringWidth(name)
        c.rect(x-width/2-2, 213, width+4, 14, stroke=0, fill=1)
        c.setFillColorRGB(.1, .2, .3)
        c.drawString(x-width/2, 216.2, name)
    if mark:
        c.drawString(30, 410, "Another walk")
    c.save()
    return buf.getvalue()


class VisualInk(TestCase):
    def test_identifies_which_name_or_line_changed(self):
        clean = plate()
        self.assertEqual(names(clean), ["Ash", "Dune", "Hill", "Oak", "West"])
        self.assertEqual(detect(clean), [])
        self.assertEqual(verify(clean, plate(43), "association"), "Ash")
        self.assertEqual(verify(clean, plate(route=FAINT), "hierarchy"), "route")

    def test_rejects_partial_ties_conflicts_and_contaminated_controls(self):
        for before, after in [
            (plate(), b"truncated"),
            (plate(), plate(37)),
            (plate(), plate(43, mark=True)),
            (plate(), plate(43, route=FAINT)),
            (plate(), plate(43, stream=209)),
            (plate(43), plate()),
            (plate(), plate(route=FAINT)),
            (plate(), plate()),
        ]:
            with self.assertRaises(ValueError):
                verify(before, after, "association")
        with self.assertRaisesRegex(ValueError, "Unknown defect"):
            verify(plate(), plate(43), "route")

    def test_hierarchy_change_requires_the_key_width_and_ink(self):
        for bad in (dict(route=FAINT, mark=True), dict(route=FAINT, key=STRONG), dict(key=FAINT),
                    dict(route=(FAINT[0], STRONG[1])), dict(route=(STRONG[0], FAINT[1]))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify(plate(), plate(**bad), "hierarchy")

    def test_rejects_unrelated_raster_changes_and_missing_ink(self):
        for kind, altered in (("association", plate(43)), ("hierarchy", plate(route=FAINT))):
            clean = plate()
            before, after = (raster(pdf, 0, 144) for pdf in (clean, altered))
            for area in ((1, 1, 3, 3), (60, 818, 108, 838) if kind == "hierarchy" else (60, 0, 1000, 800)):
                changed = after.copy()
                changed.paste(before.crop(area), area)
                if area[0] == 1:
                    changed.putpixel((1, 1), (0, 0, 0))
                with (
                    patch("chart_chandler.evaluate.visual_ink.raster", side_effect=[before, changed, after]),
                    self.assertRaises(ValueError),
                ):
                    verify(clean, altered, kind)

    def test_unexpected_pixel_inside_the_route_is_rejected(self):
        clean, altered = plate(), plate(route=FAINT)
        before, expected = (raster(pdf, 0, 144) for pdf in (clean, altered))
        actual = expected.copy()
        actual.putpixel((200, 498), (0, 0, 255))  # Center of the horizontal trail.
        with (
            patch("chart_chandler.evaluate.visual_ink.raster", side_effect=[before, actual, expected]),
            self.assertRaisesRegex(ValueError, "Unexpected pixels"),
        ):
            verify(clean, altered, "hierarchy")

    def test_segment_hidden_in_both_renders_cannot_pass_on_the_whole_trail_average(self):
        clean, altered = plate(), plate(route=FAINT)
        before, after = (raster(pdf, 0, 144) for pdf in (clean, altered))
        for image in (before, after):
            image.paste((255, 255, 255), (320, 480, 486, 520))
        with (
            patch("chart_chandler.evaluate.visual_ink.raster", side_effect=[before, after, after]),
            self.assertRaisesRegex(ValueError, "No visible contrast reduction"),
        ):
            verify(clean, altered, "hierarchy")

    def test_printer_pairs_meet_the_independent_specification(self):
        for seed, kind in enumerate(("association", "hierarchy")):
            with self.subTest(kind=kind), TemporaryDirectory() as folder:
                render_pair(Path(folder), seed, kind)
                clean, altered = (Path(folder, file).read_bytes() for file in ("clean.pdf", "altered.pdf"))
                target = verify(clean, altered, kind)
                self.assertEqual(names(clean), names(altered))
                self.assertEqual(detect(clean), [])
                self.assertEqual(detect(altered), [(target, kind)])
