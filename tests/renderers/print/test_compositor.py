"""Public, synthetic stop-placement exercises independent of the reading tasks."""
from itertools import combinations
import json
from unittest import TestCase
from unittest.mock import patch

from shapely import union_all
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers import atlas, typefaces
from chart_chandler.renderers.print import compositor, press


class CompositorTests(TestCase):
    font = press.Font("Helvetica-Bold")
    route = LineString([(0, 112), (342, 112)])

    def compose(self, stops, mode="preferred", **obstacles):
        return compositor.layout(stops, self.route, obstacles.get("roads"), self.font,
                                 mode, (342, 468), obstacles.get("streams"), obstacles.get("water"), 14)

    def test_nearby_features_change_attachment_without_moving_the_point(self):
        stop = dict(id="a", name="North Lake", point=(170, 112))
        caption = self.compose([stop])["a"]
        self.assertLess(caption.bounds[3], 112)
        self.assertAlmostEqual(caption.x + caption.width/2, 170)
        line = LineString([(0, 94), (342, 94)])
        for obstacles in ({"roads": line}, {"streams": line}, {"water": box(0, 10, 342, 109)}):
            with self.subTest(obstacles=obstacles):
                shifted = self.compose([stop], **obstacles)["a"]
                self.assertGreater(shifted.bounds[1], 112)
                self.assertFalse(shifted.leader)
                self.assertEqual(stop["point"], (170, 112))

    def test_targeted_repair_only_repositions_one_caption(self):
        from chart_chandler.design.alternatives import candidates

        request = json.loads((ROOT / "examples/agents/crossings.json").read_bytes())
        option = candidates(propose(request))["field"]
        plan = plan_for(option["spec"], json.loads(read("juniper-wash", ROOT)))
        face = press.Font(option["treatment"]["stop_face"])
        plate = atlas.Plate(plan["features"], plan["pages"][0], face, "preferred", lettering="compositor")
        before = dict(plate.labels)
        feature = "route-start"
        for action in ("alternates", "leaders"):
            with self.subTest(action=action), patch.object(atlas, "_candidates", side_effect=AssertionError):
                plate.labels = before.copy()
                plate.reposition(feature, action)
                moved = plate.labels[feature]
                self.assertIsInstance(moved, compositor.Caption)
                self.assertEqual(bool(moved.leader), action == "leaders")
                self.assertEqual([k for k in before if plate.labels[k] != before[k]], [feature])
                self.assertFalse(any(compositor._collision(moved, other)
                                     for k, other in before.items() if k != feature))
                plate.labels = before.copy()
                plate.reposition(feature, action)
                self.assertEqual(plate.labels[feature], moved)
        with patch.object(compositor, "_slots", return_value=()):
            plate.reposition(feature, "alternates")
        self.assertEqual(plate.labels[feature], moved)

    def test_dense_cluster_repairs_with_uncrossed_leaders(self):
        stops = [dict(id=str(x), point=(x, 106 + abs(x - 170)*.30), name=f"Willow Brook {x}")
                 for x in (130, 150, 170, 190, 210)]
        self.route = LineString([s["point"] for s in stops])
        for direct in ("preferred", "alternates"):
            labels = self.compose(stops, direct)
            self.assertEqual(len(labels), len(stops))
            self.assertTrue(all(not label.leader for label in labels.values()))
            self.assertTrue(any(box(*a.bounds).intersects(box(*b.bounds))
                                for a, b in combinations(labels.values(), 2)))
        repaired = self.compose(stops, "leaders")
        self.assertEqual(repaired, self.compose(stops[::-1], "leaders"))
        self.assertTrue(any(label.leader for label in repaired.values()))
        for stop in stops:
            caption = repaired[stop["id"]]
            self.assertEqual(caption.size, 14)
            self.assertGreaterEqual(self.route.distance(box(*caption.bounds)), 3)
            if caption.leader:
                self.assertEqual(caption.leader[0], stop["point"])
                self.assertTrue(box(*caption.bounds).contains(Point(caption.leader[-1])))
        for a, b in combinations(repaired.values(), 2):
            self.assertTrue(box(*a.bounds).disjoint(box(*b.bounds)))
            if a.leader:
                self.assertFalse(LineString(a.leader).intersects(box(*b.bounds)))
            if b.leader:
                self.assertFalse(LineString(b.leader).intersects(box(*a.bounds)))

    def test_when_stop_distances_tie_connect_the_name_instead_of_guessing(self):
        stops = [dict(id=str(x), point=(x, 112), name=f"Willow Brook {x}") for x in (105, 125, 145, 165, 185)]
        labels = self.compose(stops)
        self.assertEqual(set(labels), {s["id"] for s in stops})
        self.assertTrue(labels["145"].leader)
        self.assertEqual(labels["145"].leader[0], (145, 112))

    def test_invalid_requests_cannot_silently_drop_names(self):
        stop = dict(id="a", name="A", point=(170, 112))
        for stops, stage in (([stop, stop], "leaders"), ([stop], "other"),
                             ([dict(stop, name="W"*40)], "leaders"), ([dict(stop, name="")], "preferred")):
            with self.assertRaises(ValueError):
                self.compose(stops, stage)

    def test_public_overview_and_two_sheet_series_with_both_font_engines(self):
        for source, family, count in (("reed-fen", "overview", 1), ("pine-inlet", "series", 2),
                                      ("copper-vale", "overview", 1), ("granite-spur", "series", 2)):
            request = dict(geography={"source": source}, audience="Walkers", needs=["paper"],
                           page_budget=count, purpose="Trace stops along the trail", layout=family)
            spec, = drafts(propose(request))
            plan = plan_for(spec, json.loads(read(source, ROOT)))
            self.assertEqual(len(plan["pages"]), count)
            faces = [self.font, typefaces.typeface("Strong")]
            local = atlas.FONT_DIR / "Trebuchet MS Bold.ttf"
            if local.is_file():
                faces.append(atlas.Font(fontfile=str(local)))
            for face in faces:
                for page in plan["pages"]:
                    # Use the original public plate only to prepare this test geometry.
                    with patch.object(atlas, "_layout", return_value={}):
                        plate = atlas.Plate(plan["features"], page, face, "preferred")

                    def lines(kind):
                        return MultiLineString([p for k, p in plate.paths if k == kind])

                    route = lines("route")
                    water = union_all([Polygon(p) for k, p in plate.paths if k == "water"])
                    with (patch.object(atlas, "_layout", side_effect=AssertionError),
                          patch.object(atlas, "_candidates", side_effect=AssertionError),
                          patch.object(atlas, "Label", side_effect=AssertionError)):
                        labels = compositor.layout(plate.stops, route, lines("road"), face,
                                                   "preferred", plate.frame, lines("stream"), water, 11)
                    self.assertEqual(set(labels), set(page["stops"]))
                    masks = [box(*label.bounds) for label in labels.values()]
                    self.assertTrue(all(box(0, 0, *plate.frame).contains(mask) for mask in masks))
                    self.assertTrue(all(mask.distance(route) >= 3 for mask in masks))
                    self.assertTrue(all(a.disjoint(b) for a, b in combinations(masks, 2)))
                    for stop in plate.stops:
                        label = labels[stop["id"]]
                        self.assertEqual(label.width, face.text_length(stop["name"], fontsize=11))
                        self.assertFalse(label.leader)
                        # Actual Type 1 Helvetica Bold and TrueType Trebuchet Bold spans.
                        top, bottom = ((.793, .207) if face is self.font else (.939, .222))
                        span = box(label.x, label.baseline - 11*top, label.x + label.width, label.baseline + 11*bottom)
                        nearest = min(Point(s["point"]).distance(span) for s in plate.stops if s != stop)
                        self.assertGreaterEqual(nearest - Point(stop["point"]).distance(span),
                                                .5 if source == "copper-vale" else 2)
                        self.assertTrue(all(Point(stop["point"]).distance(mask) >= 6 for mask in masks))
