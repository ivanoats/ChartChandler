"""Print layout regression for a contour number hidden by a sheet change marker."""
import unittest

from chart_chandler.renderers.print.guidebook import check_continuation


class ContinuationTests(unittest.TestCase):
    def test_both_edges_in_plate_pixels(self):
        guide = dict(frame_in=[4.8, 6.8], continuation_y_pt=278.66)
        for key, x in (("west", 1241.18), ("east", 138)):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, f"{key} continuation would obscure 600"):
                    check_continuation(guide, key, [("600", [x, 1110.63, 61.01, 24.63])])
                check_continuation(guide, key, [("600", [916.92, 1075.74, 61.12, 25.36])])
                check_continuation(guide, key, [("600", [x, 1200, 61, 25])])
