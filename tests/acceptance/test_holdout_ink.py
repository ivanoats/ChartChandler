"""Independently drawn tiny controls plus integration with the synthetic plate printer."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas

from chart_chandler.evaluate.holdout_ink import detect, names, verify
from chart_chandler.pdf_support import raster
from chart_chandler.renderers.print.challenge import render_pair


def plate(*moved, overprint=None, offset=0, stream_start=45, mark=False, rise=120,
          color=(.12, .46, .68), width=1.1, caption=False, route=False):
    buf = BytesIO()
    c = Canvas(buf, pagesize=(620, 449), invariant=1)
    c.rect(30, 61, 560, 310)
    c.translate(0, rise)
    c.setStrokeColorRGB(*color)
    c.setLineWidth(width)
    c.line(70, stream_start, 70, 75)
    c.setStrokeColorRGB(.54, .39, .28)
    c.setLineWidth(1.5)
    c.line(180, 40, 180, 75)
    c.setFillColorRGB(.65, .83, .9)
    lake = c.beginPath()
    lake.moveTo(260, 40)
    lake.lineTo(320, 40)
    lake.lineTo(290, 78)
    lake.close()
    c.drawPath(lake, stroke=0, fill=1)
    c.setStrokeColorRGB(.75, .17, .13)
    c.setLineWidth(2.5)
    c.line(70, 90, 400 + offset, 90)
    if route:
        c.line(60, 60, 80, 60)
    if caption:
        c.drawString(452, 60, "Key")
    for i, name in enumerate(("Blue Ash", "Long Path", "Old Bend", "Rock Cut")):
        x, y = 70 + 110*i, 60 if name in moved else 120
        c.setFillColorRGB(.1, .2, .3)
        c.circle(x, 90, 4, stroke=0, fill=1)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("Helvetica-Bold", 11)
        width = c.stringWidth(name)
        c.rect(x-width/2-2, y-7, width+4, 14, stroke=0, fill=1)
        c.setFillColorRGB(.1, .2, .3)
        c.drawString(x-width/2, y-3.8, name)
    if overprint is not None:
        # Repaint some or all of the line over the stop name.
        c.setStrokeColorRGB(.12, .46, .68)
        c.setLineWidth(1.1)
        c.line(70, overprint, 70, 75)
    if mark:
        c.drawString(30, 275, "Extra caption")
    c.save()
    return buf.getvalue()


class HoldoutInk(TestCase):
    def test_identifies_the_feature_under_a_single_moved_name(self):
        clean = plate()
        self.assertEqual(names(clean), ["Blue Ash", "Long Path", "Old Bend", "Rock Cut"])
        self.assertEqual(detect(clean), [])
        for name, kind in (("Blue Ash", "stream"), ("Long Path", "road"), ("Old Bend", "water")):
            with self.subTest(kind=kind):
                altered = plate(name)
                self.assertEqual(detect(altered), [(name, kind)])
                self.assertEqual(verify(clean, altered, kind), name)

    def test_rejects_contaminated_controls_wrong_class_and_nonisolated_changes(self):
        for before, after in [
            (plate(), b"truncated PDF"),
            (plate(), plate()),
            (plate("Long Path"), plate("Long Path", "Blue Ash")),
            (plate("Blue Ash"), plate()),
            (plate(), plate("Long Path")),
            (plate(), plate("Blue Ash", "Rock Cut")),
            (plate(), plate("Blue Ash", offset=1)),
            (plate(), plate("Blue Ash", mark=True)),
            (plate(stream_start=65), plate("Blue Ash", stream_start=65)),
        ]:
            with self.assertRaises(ValueError):
                verify(before, after, "stream")

    def test_geometry_hit_without_visible_ink_loss_is_not_an_experiment(self):
        # A 56 pt start leaves a sliver of loss above the old eight-pixel
        # floor, but too little relative to the obscured length.
        for start in (45, 56):
            altered = plate("Blue Ash", overprint=start)
            self.assertEqual(detect(altered), [("Blue Ash", "stream")])
            with self.assertRaisesRegex(ValueError, "visible loss"):
                verify(plate(overprint=start), altered, "stream")

    def test_control_and_destination_must_stay_clear_of_marginalia(self):
        for bad in (dict(rise=251), dict(rise=1), dict(caption=True)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "map frame"):
                verify(plate(**bad), plate("Blue Ash", **bad), "stream")

    def test_network_identity_requires_ink_and_width_and_excludes_the_trail(self):
        for bad in (dict(color=(.54, .39, .28)), dict(width=1.2)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "network stroke"):
                verify(plate(**bad), plate("Blue Ash", **bad), "stream")
        with self.assertRaisesRegex(ValueError, "More than one defect"):
            verify(plate(route=True), plate("Blue Ash", route=True), "stream")
        with self.assertRaisesRegex(ValueError, "Unknown defect"):
            verify(plate(), plate("Blue Ash"), "route")

    def test_unrelated_pixel_change_outside_both_labels_is_rejected(self):
        before, after = plate(), plate("Blue Ash")
        changed = raster(after, 0, 144)
        changed.putpixel((5, 5), (0, 0, 0))
        images = [raster(before, 0, 144), changed]
        with (
            patch("chart_chandler.evaluate.holdout_ink.raster", side_effect=images),
            self.assertRaisesRegex(ValueError, "outside moved label"),
        ):
            verify(before, after, "stream")

    def test_actual_synthetic_pairs_match_independent_measurements(self):
        for seed, kind in enumerate(("water", "stream", "road")):
            with self.subTest(kind=kind), TemporaryDirectory() as folder:
                render_pair(Path(folder), seed, kind)
                clean = Path(folder, "clean.pdf").read_bytes()
                altered = Path(folder, "altered.pdf").read_bytes()
                target = verify(clean, altered, kind)
                self.assertEqual(names(clean), names(altered))
                self.assertEqual(detect(clean), [])
                self.assertEqual(detect(altered), [(target, kind)])
