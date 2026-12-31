"""Producer checks for opt-in print lettering on public development routes."""
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from shapely.geometry import LineString, MultiLineString, Point, box

from chart_chandler.contracts import ROOT
from chart_chandler.data.atlas import read
from chart_chandler.design.planned import plan_for
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers import atlas
from chart_chandler.renderers.print.clearance import Clearance
from chart_chandler.renderers.typefaces import typeface


def plan(source, large=False):
    needs = ["paper", "water"]
    if large:
        needs.extend(["large_type", "woodland", "monochrome"])
    proposal = propose(dict(audience="Walking groups", purpose="Trace the streams along the trail",
                            geography={"source": source}, needs=needs, page_budget=2, stream_clearance=True))
    spec, = drafts(proposal, version="0.2")
    return spec, plan_for(spec, json.loads(read(source, ROOT)))


def compose(data, page, placement="preferred", *, clearance=True):
    return atlas.Plate(data["features"], page, typeface("Strong"), placement,
                       size=data["proposal"]["label_pt"], stream_clearance=clearance)


class StreamClearance(TestCase):
    def check_plate(self, plate):
        route = MultiLineString([p for k, p in plate.paths if k == "route"])
        streams = MultiLineString([p for k, p in plate.paths if k == "stream"])
        self.assertEqual(list(plate.labels), [s["id"] for s in plate.stops])
        for stop in plate.stops:
            label = plate.labels[stop["id"]]
            mask = box(*label.bounds)
            self.assertGreater(streams.distance(mask), 1.5, stop)
            self.assertGreater(route.distance(mask), 2.25, stop)
            a, b, c, d = label.bounds
            self.assertGreaterEqual(min(a, b, plate.frame[0]-c, plate.frame[1]-d), 2)
            self.assertTrue(label.attached(stop, plate.stops))
            if label.leader:
                self.assertEqual(label.leader[0], stop["point"])
                self.assertLessEqual(LineString(label.leader).length, 90)
                self.assertTrue(mask.covers(Point(label.leader[1])))
        for first, second in combinations(plate.labels.values(), 2):
            self.assertFalse(first.conflicts(second))

    def test_full_backing_clear_at_both_print_sizes(self):
        for source in ("juniper-wash", "copper-vale"):
            for large in (False, True):
                with self.subTest(source=source, large=large):
                    spec, data = plan(source, large)
                    for page in data["pages"]:
                        plate = compose(data, page)
                        self.check_plate(plate)
                        self.assertEqual({label.size for label in plate.labels.values()}, {14 if large else 11})
                        legacy = compose(data, page, clearance=False)
                        self.assertEqual(plate.stops, legacy.stops)
                        self.assertEqual(plate.paths, legacy.paths)

    def test_automatic_retry_preserves_clear_positions(self):
        _, data = plan("juniper-wash", True)
        page = data["pages"][0]
        first = compose(data, page)
        for mode in ("alternates", "leaders"):
            retry = compose(data, page, mode)
            self.assertEqual(first.labels, retry.labels)

    def test_targeted_retry_keeps_other_names_and_avoids_the_stream(self):
        _, data = plan("juniper-wash")
        plate = compose(data, data["pages"][0])
        for action in ("alternates", "leaders"):
            original = plate.labels.copy()
            plate.reposition("stop-3", action)
            self.assertEqual([k for k in original if original[k] != plate.labels[k]], ["stop-3"])
            self.assertEqual(bool(plate.labels["stop-3"].leader), action == "leaders")
            self.check_plate(plate)

    def test_no_safe_target_keeps_existing_name(self):
        stop = dict(id="a", name="Ash Creek", point=(20, 80))
        route = LineString([(0, 80), (160, 80)])
        channels = MultiLineString([[(x, 0), (x, 160)] for x in range(0, 160, 10)])
        policy = Clearance([stop], (160, 160), route, MultiLineString([]), channels, box(1, 1, 2, 2))
        initial = {"a": atlas.Label(28, 64, 40)}
        labels = policy.layout(initial, "preferred")
        self.assertIn("a", labels)
        before = labels.copy()
        policy.reposition(stop, labels, "leaders")
        self.assertEqual(labels, before)
        self.assertTrue(any("no-clear-fit" in reason or "no-fit" in reason for reason in policy.fallbacks))
        self.assertEqual(policy.fallbacks[-1], "leaders:no-target-fit:retained")

    def test_renderer_marks_only_the_approved_print_policy(self):
        spec, data = plan("juniper-wash", True)
        with TemporaryDirectory() as folder:
            versions = atlas.render_atlas(spec, data, Path(folder))
            self.assertEqual(versions["stream_clearance"], "1")
            self.assertTrue((Path(folder) / "atlas.pdf").is_file())
            with self.assertRaisesRegex(ValueError, "standard water-aware print"):
                atlas.render_atlas(spec, data | dict(proposal=data["proposal"] | dict(
                    answers=data["proposal"]["answers"] | dict(stream_review=True))), Path(folder))
