"""Offline comparison pairs labels by identity across changed print positions."""
from copy import deepcopy
from unittest import TestCase

from scripts.clearance_view import comparison, detail, document


class ClearanceView(TestCase):
    def setUp(self):
        name = "Mill & Pond"
        sheet = dict(origin=(30, 50), media=(450, 666), labels=[dict(name=name, box=(10, 80, 45, 96))])
        control = dict(stops={"a": (name, (51, 80))}, frame=(0, 0, 342, 468))
        readings = {name: dict(stop_id="a", leader_pt=0, center_margin_pt=None, water_backing_pt2=0,
                               stacked_with=[], road_outside_dot=0, stream_outside_dot=0)}
        row = dict(page=1, leaders=0, leader_total_pt=0, leader_max_pt=0, road_outside_dot=0, stream_outside_dot=0,
                   road_hits=0, stream_hits=0)
        before = dict(render="original", evidence="checks", details=[detail(sheet, control, readings)], sheets=[row])
        self.pair = {"Before": before, "After": deepcopy(before)}

    def test_one_toggle_two_maps_with_matched_extents(self):
        self.pair["After"]["details"][0]["stops"]["Mill & Pond"]["box"] = (54, 70, 72, 110)
        result = document([comparison("Test", self.pair)])
        self.assertEqual(result.count('data-id="0"'), 1)
        self.assertEqual(result.count('data-stop="0"'), 2)
        self.assertEqual(result.count('viewBox="30 65.0 342 150"'), 2)
        self.assertIn("Mill &amp; Pond", result)

    def test_contact_counts_and_points_follow_the_selected_name(self):
        before = self.pair["Before"]["details"][0]["readings"]["Mill & Pond"]
        before["contacts"] = [dict(kind="road", point=(50, 79)), dict(kind="stream", point=(49, 78))]
        before.update(leader_pt=6, stream_outside_dot=1)
        result = comparison("Test", self.pair)
        self.assertIn('class="counts">2 → 0', result)
        self.assertIn('class="contact" cx="49" cy="78"', result)
        self.assertEqual(result.count('class="contact"'), 2)
        self.assertIn("Crossings beyond dots · 0 road · 1 stream", result)

    def test_flag_small_or_negative_text_edge_advantages(self):
        before, after = self.pair.values()
        before["details"][0]["readings"]["Mill & Pond"]["text_margin_pt"] = -.12
        after["details"][0]["readings"]["Mill & Pond"]["text_margin_pt"] = .22
        result = comparison("Test", self.pair)
        self.assertIn("Check text edge (-0.12 pt margin)", result)
        self.assertIn("Check text edge (+0.22 pt margin)", result)
        after["details"][0]["readings"]["Mill & Pond"]["text_margin_pt"] = 1
        self.assertEqual(comparison("Test", self.pair).count("Check text edge"), 1)

    def test_highlight_follows_the_printed_step(self):
        view = self.pair["After"]["details"][0]
        view["stops"]["Mill & Pond"]["steps"] = ((10, 80, 45, 88), (10, 88, 30, 96))
        result = comparison("Test", self.pair)
        self.assertIn("M10 80 H45 V88 H30 V96 H10 V88 H10 Z", result)
        self.assertEqual(result.count("<rect "), 1)

    def test_background_area_shows_small_overlaps_and_zero_separately(self):
        previous = self.pair["Before"]["details"][0]["readings"]["Mill & Pond"]
        previous["water_backing_pt2"] = .004
        result = comparison("Test", self.pair)
        self.assertIn("Background over water &lt;0.1 pt²", result)
        self.assertIn("Label backgrounds over water · &lt;0.1 pt²", result)
        self.assertIn("Background over water 0 pt²", result)
        previous["water_backing_pt2"] = 41.18
        self.assertIn("Label backgrounds over water · 41.2 pt²", comparison("Test", self.pair))

    def test_refuse_to_pair_a_changed_location(self):
        self.pair["After"]["details"][0]["stops"]["Mill & Pond"]["point"] = (48, 89)
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            comparison("Test", self.pair)
