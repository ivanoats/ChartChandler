"""Producer checks of the opt-in joint road and stream placement policy."""

from itertools import combinations
from unittest import TestCase
from unittest.mock import patch

from shapely import LineString, MultiLineString, Point, Polygon, box

from chart_chandler.renderers.atlas import Label, Plate
from chart_chandler.renderers.print import network
from chart_chandler.renderers.print.network import NetworkClearance, _best
from chart_chandler.renderers.typefaces import typeface
from tests.renderers.print.test_stream_clearance import plan


class NetworkPlacement(TestCase):
    def test_clear_backings_and_deterministic_targeted_repairs(self):
        _, data = plan("copper-vale")
        args = (data["features"], data["pages"][0], typeface("Strong"), "preferred")
        with self.assertRaisesRegex(ValueError, "requires stream clearance"):
            Plate(*args, road_clearance=True)
        first = Plate(*args, stream_clearance=True, road_clearance=True)
        self.assertFalse(first.clearance.fallbacks)
        self.assertEqual(Plate(*args, stream_clearance=True, road_clearance=True).labels, first.labels)
        policy = first.clearance
        key = first.stops[0]["id"]
        for mode in ("alternates", "leaders"):
            with self.subTest(mode=mode):
                original = first.labels.copy()
                first.reposition(key, mode)
                self.assertEqual([k for k in original if original[k] != first.labels[k]], [key])
                self.assertEqual(bool(first.labels[key].leader), mode == "leaders")
                for stop in first.stops:
                    label = first.labels[stop["id"]]
                    mask = box(*label.bounds)
                    self.assertFalse(policy.protected.intersects(mask))
                    self.assertTrue(label.attached(stop, first.stops))
                    if label.leader:
                        start, end = label.leader
                        self.assertEqual(start, stop["point"])
                        self.assertTrue(mask.covers(Point(end)))
                        self.assertLessEqual(LineString(label.leader).length, 90)
                for a, b in combinations(first.labels.values(), 2):
                    self.assertFalse(a.conflicts(b))

    def test_crossing_or_following_a_feature_costs_more_than_a_clear_leader(self):
        stop = dict(id="marker", point=(60, 60))
        road = LineString([(60, 80), (120, 80)])
        stream = LineString([(0, 58), (50, 58)])
        policy = NetworkClearance([stop], (160, 160), LineString([(40, 40), (60, 60)]), road, stream, Polygon())
        labels = [Label(x, y, 20, ((60, 60), (x, y))) for x, y in [(60, 20), (60, 100), (20, 60), (60, 10)]]
        clear, crossing, parallel, distant = [cost for cost, _ in policy._leaders(stop, labels)]
        self.assertLess(clear, distant)
        self.assertLess(distant, crossing)
        self.assertLess(distant, parallel)
        self.assertEqual(policy._leaders(stop, [Label(30, 30, 20, ((60, 60), (30, 30)))]), [])

    def test_choose_lowest_sheet_cost_even_when_first_complete_layout_fits(self):
        a, b, c = (Label(x, 10, 20) for x in (10, 60, 110))
        best, limited = _best({"a": [(2, a), (5, b)], "b": [(1, a), (18, c)]})
        self.assertFalse(limited)
        self.assertEqual(best, {"a": b, "b": a})

    def test_limit_distinguishes_truncated_complete_layout_from_failure(self):
        self.assertEqual(network.VISIT_LIMIT, 5000)
        stops = [dict(id=key, point=xy) for key, xy in [("a", (30, 30)), ("b", (90, 30))]]
        policy = NetworkClearance(stops, (160, 160), LineString(), LineString(), LineString(), Polygon())
        a, b, c = (Label(x, 10, 20) for x in (10, 60, 110))
        pools = [[(2, a), (5, b)], [(1, a), (18, c)]]
        preferred = {"a": b, "b": c}
        for limit, expected, notes in (
            (1, preferred, ["preferred:limited:retained"]),
            (2, {"a": a, "b": c}, ["preferred:limited:best"]),
            (4, {"a": b, "b": a}, []),
        ):
            policy.fallbacks.clear()
            with self.subTest(limit=limit), patch.object(network, "VISIT_LIMIT", limit), patch.object(
                policy, "_pool", side_effect=pools
            ):
                self.assertEqual(policy.layout(preferred, "preferred"), expected)
                self.assertEqual(policy.fallbacks, notes)

    def test_no_clear_road_position_records_fallback_and_does_not_hide_name(self):
        stop = dict(id="marker", point=(80, 80))
        roads = MultiLineString([[(x, 0), (x, 160)] for x in range(0, 161, 10)])
        policy = NetworkClearance(
            [stop], (160, 160), LineString([(0, 80), (160, 80)]), roads, LineString(), Polygon()
        )
        preferred = {"marker": Label(90, 50, 40)}
        for mode in ("preferred", "alternates", "leaders"):
            self.assertEqual(policy.layout(preferred, mode), preferred)
            self.assertEqual(policy.fallbacks[-1], mode + ":no-fit:retained")
        policy.reposition(stop, preferred, "leaders")
        self.assertEqual(policy.fallbacks[-1], "leaders:no-target-fit:retained")
        self.assertEqual(preferred, {"marker": Label(90, 50, 40)})
