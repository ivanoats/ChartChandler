"""Producer checks for bounded, contact-reducing placement after a full layout."""
from dataclasses import replace
import json
from math import dist
from unittest import TestCase
from unittest.mock import patch

from shapely import LineString, Point, Polygon, box

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers.atlas import Label, Plate
from chart_chandler.renderers.print import network
from chart_chandler.renderers.typefaces import typeface


class Refinement(TestCase):
    def setUp(self):
        self.a = dict(id="a", point=(40, 50))
        self.b = dict(id="b", point=(110, 50))
        self.policy = network.NetworkClearance(
            [self.a, self.b], (160, 160), LineString(), LineString([(25, 20), (60, 20)]),
            LineString([(25, 75), (60, 75)]), Polygon()
        )
        self.before = {"a": Label(30, 107, 22, ((40, 50), (40, 100))), "b": Label(70, 36, 22)}
        self.after = {"a": Label(52, 36, 22), "b": Label(99, 36, 22)}
        self.pools = {"a": [(50, self.before["a"])], "b": [(1, self.before["b"]), (2, self.after["b"])]}

    def test_free_a_better_position_by_moving_one_neighbor(self):
        self.assertTrue(self.after["a"].conflicts(self.before["b"]))
        self.assertEqual(self.policy._contacts(self.before["a"]), (0, 1))
        original = self.before.copy()
        with patch.object(self.policy, "_positions", return_value=[(5, self.after["a"])]) as search:
            revised, limited = self.policy._refine(self.before, self.pools)
            search.assert_called_once_with(self.a, self.before["a"], "refine")
        self.assertFalse(limited)
        self.assertEqual(revised, self.after)
        self.assertEqual(original, self.before)
        self.assertFalse(revised["a"].conflicts(revised["b"]))

    def test_tighten_only_lengthened_leaders_with_other_names_fixed(self):
        moved = Label(99, 116, 22, ((110, 50), (110, 109)))
        revised = dict(self.before, b=moved)
        self.policy._tighten(self.before, revised)
        self.assertIs(revised["a"], self.before["a"])
        shorter = revised["b"]
        self.assertEqual(shorter.y, moved.y - moved.size)
        self.assertEqual(shorter.rows, moved.rows)
        self.assertLess(dist(*shorter.leader), dist(*moved.leader))
        self.assertTrue(box(*shorter.bounds).covers(Point(shorter.leader[1])))
        self.assertEqual(self.policy._contacts(shorter), (0, 0))
        self.assertFalse(shorter.conflicts(revised["a"]))

    def test_tighten_skips_shorter_leaders_that_break_a_constraint(self):
        moved = Label(76, 116, 22, ((110, 50), (98, 109)))
        safe = Label(76, 114, 22, ((110, 50), (98, 107)))
        near = Label(65, 105, 22, ((110, 50), (87, 98)))
        wrong = Label(63, 105, 22, ((110, 50), (85, 98)))
        stream = LineString([(95, 80), (98, 80)])
        for reason, option, fixed, waterway in (
            ("contact", near, self.before["a"], stream),
            ("margin", wrong, self.before["a"], LineString()),
            ("neighbor", near, Label(40, 107, 22), LineString()),
        ):
            with self.subTest(reason=reason):
                policy = network.NetworkClearance(
                    [self.a, self.b], (160, 160), LineString(), LineString(), waterway, Polygon()
                )
                self.assertLess(dist(*option.leader), dist(*safe.leader))
                self.assertLess(dist(*safe.leader), dist(*moved.leader))
                # Isolate each rejection so another gate cannot hide a regression.
                self.assertEqual(policy._contacts(option), (0, int(reason == "contact")))
                margins = network._margins(option, self.b["point"], [self.a["point"]])
                self.assertEqual(min(margins) < 0, reason == "margin")
                self.assertEqual(option.conflicts(fixed), reason == "neighbor")
                before = dict(self.before, a=fixed)
                revised = dict(before, b=moved)
                with patch.object(policy, "_positions", return_value=[(1, safe), (2, option)]):
                    policy._tighten(before, revised)
                self.assertEqual(revised, dict(before, b=safe))

    def test_tighten_rechecks_the_casing_of_every_attachment(self):
        label = Label(62, 109, 24, ((40, 50), (62, 102)))

        def tips(water):
            policy = network.NetworkClearance(
                [self.a], (160, 160), LineString(), LineString(), LineString(), water
            )
            return {item.leader[1] for _, item in policy._positions(self.a, label, "tighten")
                    if item.bounds == label.bounds}

        dry = tips(Polygon())
        self.assertEqual(dry, {(62, 102), (68, 102), (74, 102), (80, 102)})
        for tip in dry:
            with self.subTest(tip=tip):
                # Put the shore just inside this casing, off the centerline.
                x = (40 + tip[0]) / 2
                water = box(x + .8, 75.9, x + 1, 76.1)
                gap = LineString([self.a["point"], tip]).distance(water)
                self.assertGreater(gap, 0)
                self.assertLess(gap, 1.125)
                self.assertEqual(tips(water), dry - {tip})

    def test_a_run_along_a_road_counts_as_one_contact(self):
        label = Label(80, 20, 22, ((15, 20), (80, 20)))
        self.assertGreater(LineString(label.leader).intersection(self.policy.roads).length, 0)
        self.assertEqual(self.policy._contacts(label), (1, 0))

    def test_staggered_rows_never_revert_to_a_solid_backing(self):
        label = Label(45, 105, 31.65, rows=(("Low", 20), ("Ridge", 30)), stepped=True)
        self.assertTrue(label.staggered)
        top, bottom = label.backings
        for water, expected in (
            (Polygon(), True),
            (box(46, 95, 50, 99), True),  # empty corner beside the shorter row
            (box(60, 95, 65, 99), False),
            (box(46, 108, 50, 112), False),
        ):
            with self.subTest(water=water):
                policy = network.NetworkClearance(
                    [self.a], (160, 160), LineString(), LineString(), LineString(), water
                )
                full, free = policy._fit([(label.x, label.y)], label, self.a["point"][1])
                self.assertFalse(full[0])
                self.assertEqual(free[0], expected)
                self.assertEqual(box(*top).union(box(*bottom)).disjoint(water), expected)

    def test_only_verified_empty_corners_can_share_space(self):
        upper = Label(25, 40, 44, size=14, rows=(("Oak", 30), ("Meadow", 44)),
                      stepped=True, centered_step=True)
        lower = Label(54, 60, 43, size=14, rows=(("Dry", 22), ("Gulch", 37)), stepped=True)
        self.assertTrue(box(*upper.bounds).intersects(box(*lower.bounds)))
        self.assertFalse(upper.conflicts(lower))
        self.assertFalse(lower.conflicts(upper))
        self.assertTrue(replace(lower, width=lower.width + 1e-10).wide_step)
        self.assertAlmostEqual(upper.backings[0][0] - upper.backings[1][0], 7)
        for changed in (replace(lower, x=53), replace(lower, y=58), replace(lower, stepped=False),
                        replace(lower, width=37 + .15 * 14), replace(lower, leader=((30, 25), (76, 45)))):
            with self.subTest(changed=changed):
                self.assertTrue(upper.conflicts(changed))
                self.assertTrue(changed.conflicts(upper))
        with self.assertRaisesRegex(ValueError, "Centered steps"):
            replace(lower, centered_step=True)

    def test_compact_guard_protects_the_stronger_association_in_either_layout(self):
        anchor = (40, 50)
        others = [(110, 50)]
        clear = Label(30, 15, 26)
        ambiguous = Label(75, 15, 26)
        worse = Label(85, 15, 26)
        for before, moved in ((clear, ambiguous), (ambiguous, clear)):
            limits = network._compact_limits(before, moved, anchor, others)
            self.assertFalse(network._preserves_margins(network._margins(ambiguous, anchor, others), limits))
        for before, moved in ((ambiguous, worse), (worse, ambiguous)):
            limits = network._compact_limits(before, moved, anchor, others)
            self.assertTrue(network._preserves_margins(network._margins(ambiguous, anchor, others), limits))
            self.assertFalse(network._preserves_margins(network._margins(worse, anchor, others), limits))

    def test_compact_search_only_moves_lengthened_names_and_respects_pair_budget(self):
        upper = Label(30, 15, 28, ((40, 50), (40, 28)), rows=(("Ash", 20), ("Well", 28)), stepped=True)
        lower = Label(50, 45, 30, rows=(("Old", 20), ("Quay", 30)))
        revised = dict(a=upper, b=lower)
        with patch.object(self.policy, "_compact_pair") as search:
            self.assertFalse(self.policy._compact(revised.copy(), revised))
            with patch.object(network, "COMPACT_PAIR_LIMIT", 0):
                self.assertTrue(self.policy._compact(self.after, revised))
            search.assert_not_called()
        self.assertEqual(revised, dict(a=upper, b=lower))

    def test_keep_complete_layout_on_blocked_move_or_exhaustion(self):
        pools = dict(self.pools, b=self.pools["b"][:1])
        with patch.object(self.policy, "_positions", return_value=[(5, self.after["a"])]):
            self.assertEqual(self.policy._refine(self.before, pools), (self.before, False))
            for limit in ("VISIT_LIMIT", "PAIR_LIMIT"):
                with self.subTest(limit=limit), patch.object(network, limit, 0):
                    self.assertEqual(self.policy._refine(self.before, self.pools), (self.before, True))

    def test_report_exhaustion_with_complete_baseline(self):
        with patch.object(self.policy, "_pool", side_effect=self.pools.values()), patch.object(
            self.policy, "_refine", return_value=(self.before, True)
        ):
            self.assertEqual(self.policy.layout(self.before, "preferred"), self.before)
            self.assertEqual(self.policy.fallbacks, ["preferred:limited:best"])

    def test_clean_sheets_and_repairs_skip_the_extra_grid(self):
        with patch.object(self.policy, "_positions") as search:
            self.assertEqual(self.policy._refine(self.after, {}), (self.after, False))
            search.assert_not_called()
        for mode in ("alternates", "leaders"):
            with patch.object(self.policy, "_pool", side_effect=self.pools.values()), patch.object(
                self.policy, "_refine"
            ) as refine:
                self.assertEqual(self.policy.layout(self.before, mode), self.before)
                refine.assert_not_called()

    def test_reject_contact_swaps_and_new_or_worsened_ambiguity(self):
        other_road = Label(30, 10, 22, ((40, 50), (40, 17)))
        self.assertEqual(self.policy._contacts(other_road), (1, 0))
        wrong_stop = Label(90, 36, 22, ((40, 50), (90, 43)))
        before = self.before["a"]
        for option in (other_road, wrong_stop):
            self.assertEqual(list(self.policy._safe(self.a, before, (0, 1), [(1, option)], improve=True)), [])
        ambiguous = Label(67, 107, 22, ((40, 50), (67, 100)))
        self.assertEqual(list(self.policy._safe(self.a, ambiguous, (0, 1), [(1, wrong_stop)], improve=True)), [])

    def test_staggered_overview_preserves_type_and_retry_geometry(self):
        request = dict(audience="Day hikers", purpose="Trace streams and roads near marked stops.",
                       geography={"source": "alder-fork"}, needs=["paper", "water", "large_type", "monochrome"],
                       page_budget=3, layout="overview", stream_clearance=True, road_clearance=True)
        spec, = drafts(propose(request), version="0.2")
        plan = plan_for(spec, json.loads(read("alder-fork", ROOT)))
        plate = Plate(plan["features"], plan["pages"][0], typeface("Strong"), "preferred",
                      size=plan["proposal"]["label_pt"], stream_clearance=True, road_clearance=True)
        policy = plate.clearance
        self.assertLessEqual(sum(sum(policy._contacts(label)) for label in plate.labels.values()), 4)
        stop = next(s for s in plate.stops if s["name"] == "West Shelf")
        label = plate.labels[stop["id"]]
        self.assertTrue(label.staggered)
        self.assertEqual(label.size, 14)
        self.assertEqual(" ".join(word for word, _ in label.rows), stop["name"])
        top, bottom = label.backings
        self.assertAlmostEqual(top[2] - bottom[2], .15 * label.size)
        self.assertEqual(top[3], bottom[1])
        for rect, (_, width) in zip(label.backings, label.rows, strict=True):
            self.assertAlmostEqual(label.row_x(width), rect[0] + label.pad)
            self.assertAlmostEqual(rect[2] - rect[0], width + 2 * label.pad)
            self.assertTrue(box(*rect).disjoint(policy.compact))
        self.assertTrue(box(*bottom).covers(Point(label.leader[1])))
        others = [s["point"] for s in plate.stops if s is not stop]
        self.assertGreater(min(network._margins(label, stop["point"], others)), 0)
        pool = policy._pool(stop, label, "leaders", targeted=True)
        self.assertTrue(pool)
        for _, trial in pool:
            self.assertFalse(trial.staggered)
            if trial.rows:
                self.assertEqual(trial.width, max(w for _, w in trial.rows))
