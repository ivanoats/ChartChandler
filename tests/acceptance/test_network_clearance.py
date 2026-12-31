"""A6 independent checks on printed stop names, backgrounds and leaders."""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import TestCase

from shapely import LineString, Point

from chart_chandler.contracts import save
from chart_chandler.evaluate import agent_screen, atlas, network_clearance as network, print_stages
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts


class NetworkClearance(TestCase):
    def test_network_version_cannot_be_omitted_or_retrofitted(self):
        stream = {"stream_clearance": True}
        both = dict(stream, road_clearance=True)
        versions = {"stream_clearance": "1", "road_clearance": "1"}
        print_stages.check_versions(both, versions)
        print_stages.check_versions(stream, {"stream_clearance": "1"})
        for answers, tools in [
            (stream, versions), ({"road_clearance": True}, versions),
            (both, {"stream_clearance": "1"}), (both, dict(versions, road_clearance="2")),
            (dict(both, road_clearance=False), versions)
        ]:
            with self.subTest(answers=answers, tools=tools), self.assertRaisesRegex(ValueError, "(?i)road clearance"):
                print_stages.check_versions(answers, tools)

    def test_distinguish_dots_points_and_parallel_runs(self):
        sheet = dict(page=1, labels=[], leaders=[[(0, 0), (40, 0)], [(2, 20), (42, 20)]])
        control = dict(objects={
            "ford": ("stream", LineString([(1, -1), (1, 2), (17, 2), (17, -1)])),
            "branch": ("stream", LineString([(17, 0), (18, 4)])),
            "lane": ("road", LineString([(24, -2), (6, -2)])),
        })
        m = network.measure(sheet, control)
        self.assertEqual((m["leader_total_pt"], m["leader_max_pt"]), (80, 40))
        self.assertEqual((m["stream_leaders"], m["stream_crossings"], m["stream_outside_dot"]), (1, 2, 1))
        self.assertEqual(m["road_crossings"], 0)
        self.assertAlmostEqual(m["parallel_pt"], 23)  # Union of [1,17] and reversed [24,6].

    def test_no_network_or_isolated_point_at_a_clipped_vertex(self):
        sheet = dict(page=1, labels=[], backings=[], leaders=[[(0, 0), (10, 0)]])
        m = network.measure(sheet, dict(objects={"end": ("road", Point(8, 0))}))
        self.assertEqual((m["road_crossings"], m["stream_crossings"], m["parallel_pt"]), (1, 0, 0.))
        m = network.measure(sheet, dict(objects={}))
        self.assertEqual((m["road_crossings"], m["stream_crossings"], m["parallel_pt"]), (0, 0, 0.))

    def test_ink_and_backing_matter_even_when_text_misses_the_centerline(self):
        sheet = dict(page=1, labels=[dict(name="Arch", size=11, box=(20, 14, 50, 26))],
                     backings=[(18, 13, 52, 27)], layers={}, leaders=[[(0, 20), (18, 20)]])
        anchors = {"Arch": (0, 20)}
        for kind, offset in (("road", 1.14), ("stream", .54)):
            control = dict(objects={"one": (kind, LineString([(40, 0), (40, 13-offset)]))})
            m = network.measure(sheet, control)
            self.assertEqual((m[kind+"_hits"], m[kind+"_backings"]), (0, 1))
            _, issues = network.inspect(sheet, control, anchors)
            self.assertIn("Arch covers a " + kind, issues[0])
        _, issues = network.inspect(dict(sheet, leaders=[]), control, anchors)
        self.assertTrue(any("needs a leader" in issue for issue in issues))
        for masks in ([], [(17, 13, 51, 27)], sheet["backings"]*2):
            with self.assertRaisesRegex(ValueError, "background"):
                network.inspect(dict(sheet, backings=masks), control, anchors)

    def test_new_obstructions_are_reported_even_when_names_overlap(self):
        labels = [dict(name=name, box=(10, 10, 40, 22)) for name in ("Gate", "Arch")]
        sheet = dict(page=1, labels=labels, symbols=[])
        issues = ["Page 1: Arch covers a stream"]
        with self.assertRaisesRegex(atlas.PlacementDefect, "overlap.*covers a stream"):
            atlas.label_check([sheet], ambiguous=issues, report_all=True)
        with self.assertRaisesRegex(atlas.PlacementDefect, "overlap$"):
            atlas.label_check([sheet], ambiguous=issues)

    def test_leader_crossing_a_trail_another_leader_or_another_name(self):
        sheet = dict(page=1, labels=[dict(name="A", size=11, box=(100, 14, 120, 26)),
                                     dict(name="B", size=11, box=(48, 14, 68, 26))],
                     backings=[(46, 13, 70, 27), (98, 13, 122, 27)], layers={},
                     leaders=[[(0, 20), (98, 20)], [(0, 25), (46, 14)]])
        control = dict(objects={"trail": ("route", LineString([(26, 0), (26, 40)]))})
        _, issues = network.inspect(sheet, control, {"A": (0, 20), "B": (0, 25)})
        for expected in ("longer than 90 pt", "crosses trail", "crosses another stop or name", "leaders cross"):
            self.assertTrue(any(expected in issue for issue in issues), issues)

    def render(self, task):
        from chart_chandler.workflow import stages

        spec, = drafts(propose(task), version="0.2")
        root = Path(self.enterContext(TemporaryDirectory()))
        paths = {key: root/key for key in ("source", "design", "render")}
        callbacks = stages(dict(hash="a"*64))
        for key, path in paths.items():
            path.mkdir()
            callbacks[key](spec, paths, path)
        return spec, paths["render"], paths["source"]

    def test_public_sheets_improve_on_experimental_placement(self):
        measurements = []
        tasks = agent_screen.protocol(True)[0]["maps"]
        for route in ("fork", "brook"):
            spec, art, source = self.render(dict(tasks[route], road_clearance=True))
            report = atlas.inspect_atlas(spec, art, source)
            self.assertFalse(report["accepted"])
            for row in report["checks"]:
                expected = "unverified" if row["id"] in {"RUN-01", "VIS-01"} else "pass"
                self.assertEqual(row["verdict"], expected, row)
            controls = atlas.controls(spec, art, source)
            sheets = atlas.layout(spec, art, len(controls))
            self.assertNotIn("stream_clearance_fallback", atlas.read(art, "run.json")["versions"])
            for sheet, control in zip(sheets, controls, strict=True):
                m = network.measure(sheet, control)
                for key in ("road_hits", "stream_hits", "road_backings", "stream_backings"):
                    self.assertEqual(m[key], 0, (route, key, m))
                measurements.append(m)

        # Bounds measured on the prior rules-only road experiment across these
        # same four sheets. Include intersections hidden beneath the 4 pt stops.
        self.assertEqual(len(measurements), 4)
        self.assertEqual(sum(m["labels"] for m in measurements), 17)
        self.assertLessEqual(sum(m["leaders"] for m in measurements), 11)
        self.assertLess(sum(m["leader_total_pt"] for m in measurements), 543.45)
        self.assertLess(max(m["leader_max_pt"] for m in measurements), 89.45)
        self.assertLess(sum(m["stream_crossings"] + m["road_crossings"] for m in measurements), 7)
        self.assertLess(sum(m["stream_outside_dot"] + m["road_outside_dot"] for m in measurements), 5)
        self.assertLess(sum(m["parallel_pt"] for m in measurements), 17.13)

    def test_rehashed_stream_only_pages_cannot_claim_road_clearance(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        spec, art, source = self.render(dict(task, road_clearance=True))
        _, earlier, _ = self.render(task)
        run = atlas.read(art, "run.json")
        for name in ("atlas.pdf", "page-01.png", "page-02.png"):
            copyfile(earlier/name, art/name)
            run["sha256"][name] = atlas.digest(art/name)
        save(art/"run.json", run)
        report = atlas.inspect_atlas(spec, art, source)
        rows = {row["id"]: row for row in report["checks"]}
        for key in ("PRT-02", "GEO-02", "DEL-01"):
            self.assertEqual(rows[key]["verdict"], "pass", rows[key])
        self.assertEqual(rows["LBL-01"]["verdict"], "fail")
        self.assertIn("covers a road", rows["LBL-01"]["observation"])
        run["versions"].pop("road_clearance")
        save(art/"run.json", run)
        with self.assertRaisesRegex(ValueError, "road clearance version"):
            atlas.delivery(spec, art)
