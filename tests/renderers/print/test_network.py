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
                    self.assertTrue(mask.disjoint(policy.blocked))
                    if label.stepped:
                        top, bottom = label.backings
                        mask = box(*top).union(box(*bottom))
                    self.assertFalse(policy.protected.intersects(mask))
                    self.assertTrue(label.attached(stop, first.stops))
                    if label.leader:
                        start, end = label.leader
                        self.assertEqual(start, stop["point"])
                        self.assertTrue(mask.covers(Point(end)))
                        self.assertLessEqual(LineString(label.leader).length, 90)
                for a, b in combinations(first.labels.values(), 2):
                    self.assertFalse(a.conflicts(b))

    def test_wrapping_keeps_the_words_and_size_and_shares_the_position_budget(self):
        font = typeface("Strong")
        stop = dict(id="marker", name="Quartz Creek", point=(80, 80))
        policy = NetworkClearance([stop], (160, 160), LineString(), LineString(), LineString(), Polygon(), font=font)
        for size in (11, 14):
            label = Label(80, 90, font.text_length(stop["name"], fontsize=size), size=size)
            pool = policy._pool(stop, label, "preferred")
            self.assertLessEqual(len({item.bounds for _, item in pool}), 48)
            self.assertLessEqual(len(pool), 48 * 3)
            self.assertFalse(pool[0][1].rows)
            wrapped = next(item for _, item in pool if item.rows)
            self.assertEqual(" ".join(word for word, _ in wrapped.rows), stop["name"])
            self.assertEqual(wrapped.size, size)
            self.assertEqual(wrapped.width, max(font.text_length(w, fontsize=size) for w in stop["name"].split()))
            a, b, c, d = wrapped.bounds
            self.assertAlmostEqual(c - a, wrapped.width + .1 * size)
            self.assertAlmostEqual(d - b, size * (16 / 11 + 1.15))
            # A targeted retry can return to one line with the original width.
            pool = policy._pool(stop, wrapped, "alternates", targeted=True)
            self.assertEqual(next(item.width for _, item in pool if not item.rows), label.width)

    def test_each_row_and_center_must_favour_the_correct_dot(self):
        first = dict(id="a", point=(40, 45))
        second = dict(id="b", point=(40, 79))
        stops = [first, second]
        label = Label(30, 58, 20, rows=(("A", 20), ("B", 10)))
        # The top line favours A, but the second line is closer to B.
        self.assertTrue(label.attached(first, stops))
        self.assertFalse(network._distinct(label, first, stops))
        self.assertTrue(network._distinct(Label(30, 58, 20), first, stops))

    def test_neighbouring_names_do_not_look_like_one_wrapped_name(self):
        top, near, clear = (Label(10, y, 40) for y in (10, 28, 36))
        self.assertFalse(top.conflicts(near))
        self.assertTrue(network._crowded(top, near))
        self.assertFalse(network._crowded(top, clear))
        best, _ = _best({"a": [(1, top)], "b": [(1, near), (2, clear)]})
        self.assertEqual(best, {"a": top, "b": clear})

    def test_crossing_or_following_a_feature_costs_more_than_a_clear_leader(self):
        stop = dict(id="marker", point=(60, 60))
        road = LineString([(60, 80), (120, 80)])
        stream = LineString([(0, 58), (50, 58)])
        policy = NetworkClearance([stop], (160, 160), LineString([(40, 40), (60, 60)]), road, stream, Polygon())
        labels = [Label(x, y, 20, ((60, 60), (x, y))) for x, y in [(60, 20), (60, 100), (20, 60), (60, 10)]]
        clear, crossing, parallel, distant = [cost for cost, _ in policy._leaders(stop, labels)]
        pond = NetworkClearance(
            [stop], (160, 160), LineString(), LineString(), LineString(), box(50, 25, 70, 40)
        )
        self.assertEqual(pond._leaders(stop, [labels[0]]), [])
        self.assertLess(clear, distant)
        self.assertLess(distant, crossing)
        self.assertLess(distant, parallel)
        self.assertEqual(policy._leaders(stop, [Label(30, 30, 20, ((60, 60), (30, 30)))]), [])

    def test_leader_casing_and_caps_keep_a_dry_gap(self):
        stop = dict(id="marker", point=(60, 60))
        leader = Label(60, 13, 20, ((60, 60), (60, 20)))
        for water in (box(61, 25, 80, 40), box(58, 10, 62, 19), box(58, 61, 62, 80)):
            self.assertTrue(LineString(leader.leader).disjoint(water))
            policy = NetworkClearance([stop], (160, 160), LineString(), LineString(), LineString(), water)
            self.assertEqual(policy._leaders(stop, [leader]), [])

    def test_equal_width_rows_use_one_centered_background(self):
        for width in (22, 22.05):
            rows = (("Top", 22), ("Bottom", width))
            label = Label(50, 60, width, rows=rows)
            self.assertEqual(len(label.backings), 1)
            for _, w in rows:
                self.assertAlmostEqual(label.row_x(w) + w / 2, 50 + width / 2)
            with self.assertRaisesRegex(ValueError, "distinct widths"):
                Label(50, 60, width + 1.65, rows=rows, stepped=True)

    def test_tightening_reserves_each_full_grid_before_scanning(self):
        stops = [dict(id=k, point=(x, 20)) for k, x in (("a", 40), ("b", 110))]
        policy = NetworkClearance(stops, (160, 160), LineString(), LineString(), LineString(), Polygon())
        direct = {s["id"]: Label(s["point"][0], 40, 20) for s in stops}
        moved = {s["id"]: Label(s["point"][0], 80, 20, (s["point"], (s["point"][0], 73))) for s in stops}
        revised = moved.copy()
        with patch.object(network, "TIGHTEN_SLOT_LIMIT", 23**2), patch.object(
            policy, "_positions", return_value=[(0, direct["a"])]
        ) as search:
            self.assertTrue(policy._tighten(direct, revised))
            search.assert_called_once_with(stops[0], moved["a"], "tighten")
        self.assertEqual(revised, {"a": direct["a"], "b": moved["b"]})

    def test_refinement_pair_exhaustion_reports_the_original_complete_layout(self):
        stops = [dict(id=k, point=(x, 50)) for k, x in (("a", 40), ("b", 110))]
        policy = NetworkClearance(stops, (160, 160), LineString(), LineString(),
                                  LineString([(25, 75), (60, 75)]), Polygon())
        initial = {"a": Label(30, 107, 22, ((40, 50), (40, 100))), "b": Label(99, 36, 22)}
        pools = [[(1, label)] for label in initial.values()]
        better = [(2, Label(30, 35, 22)), (3, Label(36, 35, 22))]
        with patch.object(network, "PAIR_LIMIT", 1), patch.object(
            policy, "_pool", side_effect=pools
        ), patch.object(policy, "_positions", return_value=better) as search:
            self.assertEqual(policy.layout(initial, "preferred"), initial)
            search.assert_called_once_with(stops[0], initial["a"], "refine")
        self.assertEqual(policy.fallbacks, ["preferred:limited:best"])

    def test_stepped_shapes_trim_only_the_shorter_row(self):
        for widths, corner, common in (
            ((40, 20), box(81, 62, 87, 66), 0),
            ((20, 40), box(53, 54, 60, 58), 2),
        ):
            rows = (("Top", widths[0]), ("Bottom", widths[1]))
            label = Label(50, 60, 40, rows=rows, stepped=True)
            top, bottom = label.backings
            self.assertEqual(top[3], bottom[1])
            self.assertEqual(top[common], bottom[common])
            for rect, width in zip(label.backings, widths, strict=True):
                self.assertAlmostEqual(rect[0] + label.pad, label.row_x(width))
                self.assertAlmostEqual(rect[2] - rect[0], width + 2 * label.pad)
                self.assertTrue(box(*rect).disjoint(corner))
            # The notched region can contain shoreline, but must still
            # protect the trail and the full stop symbol.
            anchor = dict(id="marker", point=(70, 110))
            for obstacle in ("water", "stop", "trail"):
                stops = [anchor]
                if obstacle == "stop":
                    stops.append(dict(id="nearby", point=corner.centroid.coords[0]))
                route = corner.exterior if obstacle == "trail" else LineString()
                policy = NetworkClearance(stops, (160, 160), route, LineString(), LineString(), corner)
                full, free = policy._fit([(50, 60)], label, 110)
                self.assertFalse(full[0])
                self.assertEqual(free[0], obstacle == "water")
                self.assertFalse(policy._fit([(50, 60)], label, 60)[1][0])

    def test_shore_placements_keep_leaders_on_the_actual_backings(self):
        for source, large in (("alder-fork", False), ("basalt-brook", True)):
            _, data = plan(source, large)
            plate = Plate(data["features"], data["pages"][0], typeface("Strong"), "preferred",
                          size=data["proposal"]["label_pt"], stream_clearance=True, road_clearance=True)
            policy = plate.clearance
            self.assertFalse(policy.fallbacks)
            self.assertTrue(any(label.stepped for label in plate.labels.values()))
            for stop in plate.stops:
                label = plate.labels[stop["id"]]
                for rect in label.backings:
                    self.assertTrue(box(*rect).disjoint(policy.compact))
                if label.leader:
                    line = LineString(label.leader)
                    self.assertGreater(line.distance(policy.water), 1.125)
                    self.assertTrue(line.disjoint(policy.network))
                    self.assertTrue(any(box(*rect).covers(Point(label.leader[1])) for rect in label.backings))
                if label.stepped:
                    for mode in ("alternates", "leaders"):
                        pool = policy._pool(stop, label, mode, targeted=True)
                        for _, candidate in pool:
                            if candidate.stepped:
                                self.assertEqual(len(candidate.rows), 2)
                            if candidate.leader:
                                tip = Point(candidate.leader[1])
                                self.assertTrue(any(box(*rect).covers(tip) for rect in candidate.backings))

    def test_no_dry_fit_reports_fallback_without_dropping_the_name(self):
        stop = dict(id="marker", point=(80, 80))
        policy = NetworkClearance(
            [stop], (160, 160), LineString(), LineString(), LineString(), box(0, 0, 160, 160)
        )
        preferred = {"marker": Label(90, 50, 40)}
        self.assertEqual(policy.layout(preferred, "preferred"), preferred)
        self.assertEqual(policy.fallbacks, ["preferred:no-fit:retained"])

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

    def test_pair_budget_stops_before_using_a_partial_pool(self):
        a, b, c = (Label(x, 10, 20) for x in (10, 60, 110))
        choices = {"a": [(2, a), (5, b)], "b": [(1, a), (18, c)]}
        for limit, expected, limited in ((1, None, True), (2, {"a": a, "b": c}, True), (4, {"a": b, "b": a}, False)):
            with self.subTest(limit=limit), patch.object(network, "PAIR_LIMIT", limit):
                self.assertEqual(_best(choices), (expected, limited))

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
