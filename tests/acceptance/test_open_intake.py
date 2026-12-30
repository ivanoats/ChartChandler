"""Independent intake controls. No catalog, fitting or ranking helpers from the planner."""
import json
from copy import deepcopy
from hashlib import sha256
from itertools import product
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pyproj import Proj
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from chart_chandler.intake import propose
from chart_chandler.store import DraftStore


# Approximate projected dimensions 6291 × 1219 m, 602 × 4896 m and 11389 × 983 m.
WIDE = [150.952, -30.005, 151.017, -29.995]
TALL = [18.01, 35.215, 18.015, 35.259]
LONG = [-4.03, 30, -3.912, 30.008]
FRAMES = {"overview": [540, 342], "series": [342, 468]}
# First count that covers WIDE with 8% margins and 20% overlaps at each scale.
WIDE_OPTIONS = {
    ("series", 20000, 4), ("series", 25000, 3), ("series", 30000, 3),
    ("series", 40000, 2), ("series", 50000, 2),
    ("overview", 40000, 1), ("overview", 50000, 1),
}


def request(**changes):
    return dict(purpose="Compare recording sites on opposite banks during a listening walk.",
                audience="Volunteer sound archivists working in pairs", needs=["orientation"],
                geography={"bbox": list(WIDE)}, page_budget=4) | changes


def choice(row):
    return row["family"], row["scale"], row["page_count"]


class OpenIntakeTests(TestCase):
    def result(self, answers, status="proposed"):
        original = deepcopy(answers)
        out = propose(answers)
        self.assertEqual(out["version"], "proposal-1")
        self.assertEqual(answers, original)
        self.assertEqual(out["answers"], original)
        raw = json.dumps(original, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
        self.assertEqual(out["answers_sha256"], sha256(raw).hexdigest())
        self.assertEqual(out["status"], status)
        self.assertNotIn("approval", out)
        if status != "proposed":
            self.assertIsNone(out["design"])
            self.assertEqual(out["alternatives"], [])
            self.assertTrue(out["questions"])
            self.assertTrue(all(q.strip() for q in out["questions"]))
        else:
            self.assertTrue(out["design"]["reasons"])
            self.assertTrue(out["design"]["hierarchy"])
            self.assertTrue(out["next_steps"])
        return out

    def interiors(self, design):
        """Reconstruct safe map areas from the physical frame and claimed denominator."""
        frame = FRAMES[design["family"]]
        self.assertEqual(design["frame_pt"], frame)
        self.assertEqual(len(design["pages"]), design["page_count"])
        width, height = [pt / 72 * .0254 * design["scale"] for pt in frame]
        right = None
        for page in design["pages"]:
            self.assertEqual(page["scale"], design["scale"])
            x0, y0, x1, y1 = page["extent"]
            self.assertAlmostEqual(x1-x0, width, delta=.001)
            self.assertAlmostEqual(y1-y0, height, delta=.001)
            if right is not None:
                self.assertAlmostEqual(right-x0, width*.2, delta=.001)
            right = x1
            yield box(x0+width*.08, y0+height*.08, x1-width*.08, y1-height*.08).buffer(.001)

    def test_unregistered_areas_keep_the_entire_requested_boundary(self):
        for bounds, crs, expected in (
            (WIDE, "EPSG:32756", ("series", 20000, 4)),
            (TALL, "EPSG:32634", ("series", 40000, 1)),
            (LONG, "EPSG:32630", ("series", 20000, 6)),
        ):
            with self.subTest(bounds=bounds):
                answers = request(geography={"bbox": bounds}, page_budget=6)
                plan = self.result(answers)["design"]
                self.assertEqual(choice(plan), expected)
                self.assertEqual(plan["extent"], bounds)
                self.assertEqual(plan["crs"], crs)
                self.assertIsNone(plan["source_sha256"])
                self.assertTrue(all(p["stops"] == [] for p in plan["pages"]))
                shape = box(*bounds)
                transform = Proj(crs)
                path = plan["target_path"]
                self.assertTrue(LineString(path).is_ring)
                for corner in shape.exterior.coords[:-1]:
                    self.assertLessEqual(min(dist(transform(*corner), xy) for xy in path), .001)
                perimeter = LineString([transform(*shape.exterior.interpolate(
                    i/512, normalized=True).coords[0]) for i in range(513)])
                self.assertTrue(unary_union(list(self.interiors(plan))).covers(perimeter))

    def test_budget_is_a_ceiling_and_every_offer_must_be_feasible(self):
        for updates, expected in (
            ({}, ("series", 20000, 4)),
            (dict(page_budget=3), ("series", 25000, 3)),
            (dict(page_budget=2), ("overview", 40000, 1)),
            (dict(priority="fewest_pages"), ("overview", 40000, 1)),
            (dict(priority="fewest_pages", layout="series"), ("series", 40000, 2)),
            (dict(min_width_m=3200, max_denominator=35000), ("series", 30000, 3)),
            (dict(layout="overview", min_width_m=8000), ("overview", 50000, 1)),
        ):
            with self.subTest(updates=updates):
                answers = request(**updates)
                out = self.result(answers)
                self.assertEqual(choice(out["design"]), expected)
                offers = [out["design"], *out["alternatives"]]
                if not updates:
                    self.assertTrue(out["alternatives"])
                self.assertEqual(len(set(map(choice, offers))), len(offers))
                for offer in offers:
                    family, scale, count = choice(offer)
                    self.assertIn(choice(offer), WIDE_OPTIONS)
                    self.assertIn(answers.get("layout", "auto"), ("auto", family))
                    self.assertLessEqual(count, answers["page_budget"])
                    self.assertLessEqual(scale, answers.get("max_denominator", 50000))
                    self.assertEqual(offer["frame_pt"], FRAMES[family])
                    self.assertGreaterEqual(FRAMES[family][0]/72*.0254*scale,
                                            answers.get("min_width_m", 0))

    def test_all_ranked_offers_for_900_constraint_combinations(self):
        for budget, priority, layout, width, cap in product(
            range(1, 7), ("detail", "fewest_pages"), ("series", "overview", "auto"),
            (0, 2413, 3016.25, 4200, 8000), (20000, 25000, 30000, 40000, 50000),
        ):
            constraints = dict(page_budget=budget, priority=priority, layout=layout,
                               min_width_m=width, max_denominator=cap)
            with self.subTest(**constraints):
                # Cross-multiply 72 pt/in and 254/10000 m/in to check exact width cutoffs.
                feasible = [(f, d, n) for f, d, n in WIDE_OPTIONS
                            if n <= budget and d <= cap and layout in ("auto", f)
                            and FRAMES[f][0] * 254 * d >= width * 72 * 10000]
                first, second = (1, 2) if priority == "detail" else (2, 1)
                feasible.sort(key=lambda row: (row[first], row[second], row[0]))
                out = self.result(request(**constraints), "proposed" if feasible else "blocked")
                if feasible:
                    offers = [out["design"], *out["alternatives"]]
                    self.assertEqual(list(map(choice, offers)), feasible)

    def test_reader_needs_change_treatment_without_moving_the_geography(self):
        plain = self.result(request())["design"]
        self.assertEqual((plain["medium"], plain["profile_id"], plain["label_pt"]),
                         ("print", "atlas-survey-v1", 11))
        on_screen = self.result(request(needs=["woodland", "interactive", "offline"]))["design"]
        self.assertEqual((on_screen["medium"], on_screen["profile_id"]), ("web", "atlas-heath-v1"))
        both = self.result(request(needs=["woodland", "paper", "interactive", "large_type",
                                         "monochrome"]))["design"]
        self.assertEqual((both["medium"], both["profile_id"], both["label_pt"]),
                         ("both", "atlas-ink-v1", 14))
        for color in both["palette"].values():
            self.assertEqual(len({color[1:3], color[3:5], color[5:7]}), 1)
        self.assertEqual(plain["pages"], on_screen["pages"])
        self.assertEqual(plain["pages"], both["pages"])

    def test_new_task_on_pinned_source_preserves_stop_membership_and_route(self):
        source = Path(__file__).resolve().parents[2] / "fixtures/juniper-wash.geojson"
        features = json.loads(source.read_bytes())["features"]
        project = Proj("EPSG:32626")
        stops = {f["id"]: Point(project(*f["geometry"]["coordinates"])) for f in features
                 if f["properties"]["kind"] == "stop"}
        route, = [LineString([project(*xy) for xy in f["geometry"]["coordinates"]])
                  for f in features if f["properties"]["kind"] == "route"]
        plan = self.result(request(geography={"source": "juniper-wash"}, layout="series",
                                   min_width_m=2900, needs=["monochrome"]))["design"]
        self.assertEqual(choice(plan), ("series", 25000, 3))
        self.assertEqual(plan["crs"], "EPSG:32626")
        self.assertEqual(plan["source_sha256"], sha256(source.read_bytes()).hexdigest())
        self.assertTrue(route.equals_exact(LineString(plan["target_path"]), tolerance=.001))
        interiors = list(self.interiors(plan))
        self.assertTrue(unary_union(interiors).covers(route))
        for area, page in zip(interiors, plan["pages"], strict=True):
            self.assertCountEqual(page["stops"], [key for key, point in stops.items() if area.covers(point)])

    def test_no_fit_never_silently_relaxes_a_constraint(self):
        for updates in (dict(page_budget=2, max_denominator=30000),
                        dict(layout="overview", max_denominator=35000),
                        dict(min_width_m=9600), dict(geography={"bbox": [13, 42, 13.01, 43]})):
            with self.subTest(updates=updates):
                self.result(request(**updates), "blocked")

    def test_incomplete_contradictory_and_unauthorized_requests_need_input(self):
        for answers in ({}, request(purpose=" "), request(audience=None), request(needs=[]),
                        request(needs=["paper", "paper"]), request(needs=["unrecognized"]),
                        request(needs=["paper"], medium="web"),
                        request(needs=["interactive"], medium="print"),
                        request(page_budget=True), request(page_budget=7), request(min_width_m=-1),
                        request(max_denominator=False), request(approval={"approved": True}),
                        request(brief_id="copper-vale-crossings"), request(max_cost_usd=1),
                        request(geography={"source": "../fixtures/copper-vale"}),
                        request(geography={"source": "juniper-wash", "bbox": WIDE}),
                        request(geography={"bbox": [11.99, 3, 12.01, 3.01]}),
                        request(geography={"bbox": [13, -.001, 13.01, .001]}),
                        request(geography={"bbox": [13, 3, 13, 3.01]})):
            with self.subTest(answers=answers):
                self.result(answers, "needs_input")

    def test_repeatable_proposal_cannot_be_registered_as_a_draft(self):
        answers = request(audience="Étudiants en acoustique")
        out = self.result(answers)
        self.assertEqual(out, self.result(dict(reversed(list(answers.items())))))
        store = DraftStore(Path(self.enterContext(TemporaryDirectory())) / "test.db")
        for record in (out, out["design"]):
            with self.assertRaises(ValueError):
                store.create(record | {"status": "draft"})
        self.assertEqual(store.list(), [])
