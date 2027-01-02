"""A6 independent checks on printed stop names, backgrounds and leaders."""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas
from shapely import LineString, Point, Polygon, box

from chart_chandler.contracts import digest, save
from chart_chandler.evaluate import agent_screen, atlas, network_clearance as network, planned, print_stages
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts


class NetworkClearance(TestCase):
    def test_network_version_cannot_be_omitted_or_retrofitted(self):
        stream = {"stream_clearance": True}
        both = dict(stream, road_clearance=True)
        versions = {"stream_clearance": "1", "road_clearance": "1"}
        print_stages.check_versions(both, versions)
        print_stages.check_versions(both, dict(versions, road_clearance="2"))
        print_stages.check_versions(both, dict(versions, road_clearance="3"))
        print_stages.check_versions(both, dict(versions, road_clearance="4"))
        print_stages.check_versions(both, dict(versions, road_clearance="5"))
        print_stages.check_versions(stream, {"stream_clearance": "1"})
        for answers, tools in [
            (stream, versions), ({"road_clearance": True}, versions),
            (both, {"stream_clearance": "1"}), (both, dict(versions, road_clearance="6")),
            (both, dict(versions, road_clearance=2)),
            (dict(both, road_clearance=False), versions)
        ]:
            with self.subTest(answers=answers, tools=tools), self.assertRaisesRegex(ValueError, "(?i)road clearance"):
                print_stages.check_versions(answers, tools)

    def test_best_requires_the_combined_policy_and_a_limited_search(self):
        stream = dict(stream_clearance=True, page_budget=2)
        both = dict(stream, road_clearance=True)
        versions = dict(stream_clearance="1", road_clearance="1")
        for mode in ("preferred", "alternates", "leaders"):
            note = f"1:{mode}:limited:best"
            print_stages.check_versions(both, dict(versions, stream_clearance_fallback=note))
            with self.assertRaisesRegex(ValueError, "Invalid stream clearance fallback"):
                print_stages.check_versions(stream, dict(stream_clearance="1", stream_clearance_fallback=note))
        for note in ("1:preferred:no-fit:best", "1:leaders:no-target-fit:best", "3:leaders:limited:best"):
            with self.subTest(note=note), self.assertRaisesRegex(ValueError, "Invalid stream clearance fallback"):
                print_stages.check_versions(both, dict(versions, stream_clearance_fallback=note))

    def test_network_policy_cannot_add_insets(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        for inset in ("crossing_insets", "paired_insets"):
            spec, = drafts(propose(dict(task, road_clearance=True)), version="0.2")
            request = spec["reviewed_proposal"]
            request["answers"][inset] = True
            request["answers_sha256"] = digest(request["answers"])
            spec["id"] = "planned-" + request["answers_sha256"] + "-print"
            with self.subTest(inset=inset), self.assertRaisesRegex(ValueError, "Stream clearance"):
                planned.binding(spec)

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

    def test_water_interior_backing_shore_and_leader_contacts_are_v3_defects(self):
        sheet = dict(page=1, labels=[dict(name="Rise", size=11, box=(20, 14, 50, 26))],
                     backings=[(18, 13, 52, 27)], layers={}, leaders=[[(0, 20), (18, 20)]])
        anchors = {"Rise": (0, 20)}
        for fill, counts in [
            (box(-1, 0, 60, 40), (1, 1, 1)),   # Entirely inside, without crossing the shore.
            (box(51, 15, 54, 19), (0, 1, 0)),  # Only the background covers the lake.
            (box(52, 15, 54, 19), (0, 1, 0)),  # Tangent, zero overlap area.
            (box(1, 21, 2, 22), (0, 0, 1)),    # Only the casing touches, beneath the dot.
            (box(4, 21.13, 6, 23), (0, 0, 0)),
        ]:
            for projected in (True, False):
                control = dict(objects={"lake": ("water", fill)} if projected else {})
                layers = {} if projected else {"water": [list(fill.exterior.coords)]}
                with self.subTest(source=projected, lake=fill.bounds):
                    for version in ("1", "2", "3", "4", "5"):
                        s = dict(sheet, layers=layers, road_clearance=version)
                        m = network.measure(s, control)
                        self.assertEqual((m["water_hits"], m["water_backings"], m["water_leaders"]), counts)
                        issues = network.inspect(s, control, anchors)[1]
                        self.assertEqual(len(issues), (counts[1]+counts[2]) if version in ("3", "4", "5") else 0)
                        self.assertTrue(all("Rise" in i and "open water" in i for i in issues))
        for bad in [[(0, 0), (7, 6), (4, 2)], [(0, 0), (7, 6), (0, 6), (7, 0), (0, 0)]]:
            with self.assertRaisesRegex(ValueError, "open water fill"):
                network.inspect(dict(sheet, road_clearance="3", layers={"water": [bad]}), dict(objects={}), anchors)

    def test_historical_proofs_ignore_invalid_pdf_rings_but_keep_other_water(self):
        # A valid printed lake covers the leader and a projected one covers
        # the text. Neither malformed ring can supply area evidence.
        rings = [[(2, 20), (4, 22), (6, 20)], [(20, 14), (50, 26), (20, 26), (50, 14), (20, 14)],
                 list(box(10, 18, 12, 22).exterior.coords)]
        sheet = dict(page=1, labels=[dict(name="Rise", size=11, box=(20, 14, 50, 26))],
                     backings=[(18, 13, 52, 27)], layers={"water": rings}, leaders=[[(8, 20), (18, 20)]],
                     symbols=[dict(box=(4, 16, 12, 24))])
        control = dict(stops={"rise": ("Rise", (8, 20))}, objects={"pond": ("water", box(25, 18, 29, 22))})
        for version in (None, "1", "2"):
            s = dict(sheet, road_clearance=version)
            self.assertFalse(network.inspect(s, control, {"Rise": (8, 20)})[1])
            m = network.measure(s, control)
            self.assertEqual((m["water_hits"], m["water_backings"], m["water_leaders"]), (1, 1, 1))
            row = network.associations(s, control)["Rise"]
            self.assertEqual((row["water_text_pt2"], row["water_backing_pt2"], row["water_pt"]), (16, 16, 2))
        for bad in rings[:2]:
            for evaluate in (network.associations, network.measure):
                with self.assertRaisesRegex(ValueError, "open water fill"):
                    evaluate(dict(sheet, road_clearance="3", layers={"water": [bad]}), control)

    def test_stepped_backing_requires_adjacent_fills_and_measured_aligned_rows(self):
        a = dict(name="Beech", size=11, font="LiberationSans-Bold", color=23,
                 box=(20, 17.675, 50, 29.675), baseline=27.475)
        b = dict(a, name="Run", box=(20, 30.325, 40, 42.325), baseline=40.125)
        top, bottom = (19.45, 16.675, 50.55, 30), (19.45, 30, 40.55, 43.325)

        def grouped(rects, last=b, version="3"):
            sheet = dict(page=1, labels=[last, a], backings=rects, leaders=[], layers={}, road_clearance=version)
            network.group_lines(sheet, version, 11, 23)
            return sheet

        s = grouped([bottom, top])
        self.assertEqual(s["labels"][0]["steps"], (top, bottom))
        anchors = {"Beech Run": (12, 24)}
        for lake, counts in [(box(41, 32, 60, 36), (0, 0)), (box(40.5, 32, 60, 36), (0, 1)),
                             (box(34, 25, 36, 37), (1, 1))]:
            control = dict(objects={"lake": ("water", lake)})
            m = network.measure(s, control)
            self.assertEqual((m["water_hits"], m["water_backings"]), counts)
            self.assertEqual(len(network.inspect(s, control, anchors)[1]), counts[1])
        for bad in ([top], [bottom, bottom, top], [top, top, bottom], [top, bottom, (*top[:3], bottom[3])],
                    [top, (19.45, 30.1, 40.55, 43.425)]):
            with self.assertRaisesRegex(ValueError, "stepped background"):
                grouped(bad)
        with self.assertRaisesRegex(ValueError, "background padding"):
            grouped([top, bottom], dict(b, box=(21, 30.325, 39, 42.325)))
        self.assertEqual(len(grouped([top, bottom], version="2")["labels"]), 2)

    def test_adjacent_stepped_names_sharing_a_left_edge(self):
        def group(gap, width):
            fills, labels = [], []
            for words, dy, w in [(("Beech", "Run"), 0, 30), (("Fresh", "Cut"), 26.65+gap, width)]:
                fills.extend([(19.45, 16.675+dy, 20.55+w, 30+dy), (19.45, 30+dy, 10.55+w, 43.325+dy)])
                for i, word in enumerate(words):
                    y = dy + i*12.65
                    labels.append(dict(name=word, size=11, font="LiberationSans-Bold", color=23,
                                       box=(20, 17.675+y, 20+w-i*10, 29.675+y), baseline=27.475+y))
            sheet = dict(labels=labels, backings=fills[::2]+fills[1::2])
            network.group_lines(sheet, "3", 11, 23)
            return sheet["labels"]

        for gap, width in ((12, 16), (0, 30)):
            first, second = group(gap, width)
            self.assertEqual((first["name"], second["name"]), ("Beech Run", "Fresh Cut"))
            self.assertAlmostEqual(second["steps"][0][1]-first["steps"][1][3], gap)
        # The middle two fills could also be a top and a bottom.
        with self.assertRaisesRegex(ValueError, "ambiguous stepped background"):
            group(0, 16)

    def test_v4_accepts_a_shorter_top_row_extending_point_fifteen_em_right(self):
        def grouped(size=11, version="4", offset=.15, width=20, seam=0, inset=0):
            pad, step = size*.05, size*1.15
            half = size*8/11-1+step/2
            baseline = 30+3.8*size/11
            right = 50+size*offset
            first = dict(name="Fern", size=size, font="LiberationSans-Bold", color=23,
                         box=(right-width+inset, 30-step/2-6, right-inset, 30-step/2+6), baseline=baseline-step/2)
            last = dict(first, name="Steps", box=(20, 30+step/2-6, 50, 30+step/2+6), baseline=baseline+step/2)
            top = (right-width-pad, 30-half, right+pad, 30)
            bottom = (20-pad, 30+seam, 50+pad, 30+half)
            sheet = dict(labels=[last, first], backings=[bottom, top], leaders=[], layers={},
                         page=1, road_clearance=version)
            network.group_lines(sheet, version, size, 23)
            return sheet

        for size in (11, 14):
            sheet = grouped(size)
            self.assertEqual(len(sheet["labels"]), 1)
            label = sheet["labels"][0]
            self.assertEqual(label["box"][::2], (20, 50+size*.15))
            top, bottom = label["steps"]
            self.assertEqual(sheet["backings"], [(bottom[0], top[1], top[2], bottom[3])])
            # The overhang itself must still clear the water.
            pond = box(51, 22, 52, 28)
            control = dict(objects={"pond": ("water", pond)})
            issues = network.inspect(sheet, control, {"Fern Steps": (28, 51)})[1]
            self.assertEqual(issues, ["Page 1: Fern Steps covers open water"])
        for size in (11, 14):
            offset = min(.5, 6/size)
            grouped(size, version="5")
            grouped(size, version="5", offset=offset)
            centered = -5/size  # 20 pt first line centered on 30 pt second line
            grouped(size, version="5", offset=centered)
            for version, shift in (("4", offset), ("5", offset+.01), ("5", offset-.01), ("5", .4),
                                   ("4", centered), ("5", centered+.01), ("5", centered-.01)):
                with self.subTest(size=size, version=version, shift=shift), self.assertRaisesRegex(
                    ValueError, "stepped background"
                ):
                    grouped(size, version=version, offset=shift)
        # Centered words can still have the wrong padding on either side.
        for version, offset in (("3", 0), ("4", 0), ("4", .15), ("5", .5), ("5", -5/11)):
            with self.subTest(version=version, offset=offset), self.assertRaisesRegex(ValueError, "background padding"):
                grouped(version=version, offset=offset, inset=.1)
        for change in (dict(version="3"), dict(offset=.14), dict(offset=.16), dict(offset=-.15),
                       dict(width=29.99), dict(width=30), dict(width=32), dict(seam=.01)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "stepped background"):
                grouped(**change)

    @staticmethod
    def corner_pair(gap=4., rise=1., offset=6., version="5", centered=False):
        # Two 14 pt names. The first word of the upper name is centered or
        # flush right. The lower name has a rightward offset on its top row.
        sheet = dict(page=1, road_clearance=version, backings=[], labels=[], symbols=[], layers={}, leaders=[])
        half = 14*8/11-1+8.05
        lower_y = 40+half+rise
        lower_x = 69+1.4+gap-(37+offset-22)
        for name, x, width, seam, direction in (
            ("Oak", 32 if centered else 39, 30, 40, -1), ("Meadow", 25, 44, 40, 1),
            ("Dry", lower_x+37+offset-22, 22, lower_y, -1), ("Gulch", lower_x, 37, lower_y, 1)
        ):
            y = seam + direction*8.05
            sheet["labels"].append(dict(name=name, box=(x, y-7.8, x+width, y+7.8),
                                        baseline=y+3.8*14/11, color=23, size=14, font="LiberationSans-Bold"))
            sheet["backings"].append((x-.7, seam-half if direction < 0 else seam,
                                      x+width+.7, seam if direction < 0 else seam+half))
        network.group_lines(sheet, version, 14, 23)
        return sheet

    def test_only_verified_empty_corners_can_interleave(self):
        sheet = self.corner_pair()
        labels = sheet["labels"]
        self.assertEqual(len(labels), 2)
        self.assertTrue(box(*labels[0]["box"]).intersects(box(*labels[1]["box"])))
        atlas.label_check([sheet])
        sheet["labels"].reverse()
        atlas.label_check([sheet])
        atlas.label_check([self.corner_pair(centered=True)])
        for options in (dict(gap=3.99), dict(rise=.99), dict(gap=-.5), dict(offset=2.1),
                        dict(offset=2.1, version="4"), dict(offset=0)):
            with self.subTest(options=options), self.assertRaisesRegex(atlas.PlacementDefect, "overlap"):
                atlas.label_check([self.corner_pair(**options)])
        for field in ("rows", "steps", "lines"):
            sheet = self.corner_pair()
            sheet["labels"][0].pop(field)
            with self.subTest(field=field), self.assertRaisesRegex(atlas.PlacementDefect, "overlap"):
                atlas.label_check([sheet])
        sheet = self.corner_pair()
        sheet["steps"].clear()
        with self.assertRaisesRegex(atlas.PlacementDefect, "overlap"):
            atlas.label_check([sheet])

    def test_interleaving_reserves_space_for_press_trim(self):
        for edition, gap, rise in (("field", 4., 1.225), ("transit", 4.45, 1.45)):
            trim = dict(press_clearance=edition, composition="frieze")
            with self.subTest(edition=edition):
                atlas.label_check([self.corner_pair(gap, rise) | trim])
                for sheet in (self.corner_pair(gap-.01, rise), self.corner_pair(gap, rise-.01)):
                    with self.assertRaisesRegex(atlas.PlacementDefect, "overlap"):
                        atlas.label_check([sheet | trim])

    def test_painted_corners_need_clearance_even_when_the_text_envelopes_miss(self):
        for rise, expected in ((1., []), (.99, ["Page 1: Oak Meadow / Dry Gulch overlap"])):
            sheet = self.corner_pair(gap=20.1, rise=rise)
            labels = sheet["labels"]
            self.assertEqual(len(labels), 2)
            self.assertFalse(box(*labels[0]["box"]).intersects(box(*labels[1]["box"])))
            anchors = {"Oak Meadow": (47, 40), "Dry Gulch": (92, 58)}
            self.assertEqual(network.inspect(sheet, dict(objects={}), anchors)[1], expected)

    def test_empty_corner_cannot_mask_a_symbol_or_a_protruding_row(self):
        sheet = self.corner_pair()
        sheet["symbols"].append(dict(box=(60, 42, 68, 50)))
        with self.assertRaisesRegex(atlas.PlacementDefect, "overlaps stop symbol"):
            atlas.label_check([sheet])
        sheet = self.corner_pair()
        first = sheet["labels"][0]["rows"][0]
        first["box"] = (*first["box"][:3], 40.1)
        with self.assertRaisesRegex(atlas.PlacementDefect, "overlap"):
            atlas.label_check([sheet])

    def test_right_aligned_step_rejects_a_leader_ending_in_the_notch(self):
        a = dict(name="Fern", size=11, font="LiberationSans-Bold", color=23,
                 box=(30, 17.675, 50, 29.675), baseline=27.475)
        b = dict(a, name="Steps", box=(20, 30.325, 50, 42.325), baseline=40.125)
        sheet = dict(page=1, labels=[a, b], backings=[(29.45, 16.675, 50.55, 30), (19.45, 30, 50.55, 43.325)],
                     leaders=[[(23, 60), (23, 43.325)]], layers={}, road_clearance="3")
        network.group_lines(sheet, "3", 11, 23)
        control = dict(objects={"lake": ("water", box(19, 18, 28, 29)),
                                "road": ("road", LineString([(22, 20), (22, 26)])),
                                "creek": ("stream", LineString([(23, 24), (26, 24)]))})
        m = network.measure(sheet, control)
        for key in ("road_hits", "road_backings", "stream_hits", "stream_backings"):
            self.assertEqual(m[key], 0, key)
        anchors = {"Fern Steps": (23, 60)}
        self.assertFalse(network.inspect(sheet, control, anchors)[1])
        sheet["leaders"] = [[(23, 60), (23, 20)]]
        with self.assertRaisesRegex(ValueError, "Leader misses background"):
            network.inspect(sheet, control, anchors)

    def test_leader_must_start_at_one_unique_stop(self):
        sheet = dict(page=1, labels=[dict(name="Arch", size=11, box=(20, 14, 50, 26))],
                     backings=[(18, 13, 52, 27)], layers={}, leaders=[[(0, 20), (18, 20)]])
        for anchors in ({"Arch": (1, 20)}, {"Arch": (0, 20), "Gate": (.05, 20)}):
            with self.assertRaisesRegex(ValueError, "Page 1: unbound or duplicate leader"):
                network.inspect(sheet, dict(objects={}), anchors)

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

    def test_stop_associations_report_crossings_stacks_and_competing_markers(self):
        sheet = dict(page=1, labels=[dict(name="Rise", size=11, box=(44, 14, 80, 26)),
                                     dict(name="Pass", size=11, box=(40, 32, 82, 44))],
                     backings=[(38, 31, 84, 45), (42, 13, 82, 27)],
                     leaders=[[(0, 20), (42, 20)]],
                     symbols=[dict(box=(56, 48, 64, 56)), dict(box=(-4, 16, 4, 24))])
        control = dict(stops={"B": ("Pass", (60, 52)), "A": ("Rise", (0, 20))}, objects={
            "ford": ("stream", LineString([(1, 10), (1, 30), (25, 30), (25, 10)])),
            "bridge": ("road", LineString([(36, 12), (36, 22)])),
            "pond": ("water", box(30, 14, 46, 26)),
        })
        rows = network.associations(sheet, control)
        rise, direct = rows["Rise"], rows["Pass"]
        self.assertEqual((rise["stop_id"], rise["leader_pt"], direct["leader_pt"]), ("A", 42, 0))
        self.assertEqual((rise["stream_crossings"], rise["stream_outside_dot"], rise["road_outside_dot"]), (2, 1, 1))
        self.assertEqual((rise["water_pt"], rise["water_backing_pt2"]), (12, 48))
        self.assertCountEqual(rise["contacts"], [dict(kind="stream", point=(1, 20)),
                                                 dict(kind="stream", point=(25, 20)),
                                                 dict(kind="road", point=(36, 20))])
        self.assertEqual(direct["contacts"], [])
        run = dict(control, objects={"road": ("road", LineString([(1, 20), (5, 20)]))})
        contact = network.associations(sheet, run)["Rise"]
        self.assertEqual(contact["contacts"], [dict(kind="road", point=(3, 20))])
        self.assertEqual((contact["road_crossings"], contact["road_outside_dot"]), (1, 1))
        self.assertEqual((direct["stacked_with"], rise["stacked_with"]), (["Rise"], ["Pass"]))
        self.assertEqual((rise["nearest_other"], rise["margin_pt"]), ("Pass", -18))
        self.assertEqual((rise["text_nearest_other"], rise["text_margin_pt"]), ("Pass", -18))
        self.assertEqual(rise["row_center_margins_pt"], [rise["center_margin_pt"]])
        self.assertLess(rise["center_margin_pt"], 0)
        self.assertGreater(direct["center_margin_pt"], 0)
        for bad in (dict(sheet, leaders=[[(60, 52), (42, 20)]]), dict(sheet, symbols=sheet["symbols"][:1])):
            with self.assertRaises(ValueError):
                network.associations(bad, control)

    def test_two_lines_require_one_shared_backing_and_matching_type(self):
        first = dict(name="West", size=11, font="LiberationSans-Bold", color=23,
                     box=(20, 17.675, 50, 29.675), baseline=27.475)
        last = dict(first, name="Shelf", box=(22, 30.325, 48, 42.325), baseline=40.125)
        rect = (19.45, 16.675, 50.55, 43.325)

        def group(rows, masks, version="2"):
            s = dict(labels=rows, backings=masks)
            network.group_lines(s, version, 11, 23)
            return s["labels"]

        # A geometric match must not depend on PDF content-stream order.
        label, = group([last, first], [rect])
        self.assertEqual((label["name"], label["box"], label["lines"]), ("West Shelf", (20, 17.675, 50, 42.325), 2))
        self.assertEqual(len(group([first, last], [(18, 16, 52, 30), (20, 31, 50, 45)])), 2)
        with self.assertRaisesRegex(ValueError, "earlier placement"):
            group([first, last], [rect], "1")
        self.assertEqual(label["rows"], (first, last))
        self.assertNotIn("steps", label)
        # The independent per-sheet inventory determines which names are valid.
        wrong = group([first, dict(last, name="Bend")], [rect])
        with self.assertRaisesRegex(ValueError, "missing or unexpected name"):
            atlas.registered_stops(dict(page=1, labels=wrong), {"stop": ("West Shelf", (5, 30))})
        for changed in (dict(name="Two Words"), dict(baseline=41), dict(box=(23, 30.325, 49, 42.325)),
                        dict(color=24), dict(size=10), dict(font="LiberationSans-Regular")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                group([first, dict(last, **changed)], [rect])
        for rows, masks in (([first], [rect]), ([first, last, first], [rect]), ([first, last], [rect, rect])):
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                group(rows, masks)

    def render(self, task, *, repair=None):
        from chart_chandler.workflow import stages

        spec, = drafts(propose(task), version="0.2")
        root = Path(self.enterContext(TemporaryDirectory()))
        paths = {key: root/key for key in ("source", "design", "render")}
        callbacks = stages(dict(hash="a"*64))
        for key, path in paths.items():
            path.mkdir()
            options = {"repair": repair} if repair and key == "render" else {}
            callbacks[key](spec, paths, path, **options)
        return spec, paths["render"], paths["source"]

    def test_v2_rejects_competing_centers_and_stacks_independently(self):
        sheet = dict(page=1, labels=[dict(name="A", box=(20, 14, 70, 26), size=11),
                                     dict(name="B", box=(34, 50, 60, 62), size=11)],
                     layers={}, backings=[(18, 13, 72, 27), (32, 49, 62, 63)], leaders=[])
        anchors = {"A": (10, 20), "B": (46, 40)}
        control = dict(objects={})
        # A's left edge is nearest its own dot but the center is nearer B.
        self.assertFalse(list(atlas._attachments(sheet, anchors)))
        self.assertFalse(network.inspect(dict(sheet, road_clearance="1"), control, anchors)[1])
        sheet["road_clearance"] = "2"
        _, issues = network.inspect(sheet, control, anchors)
        self.assertEqual(len(issues), 1)
        self.assertIn("A text center", issues[0])
        linked = dict(sheet, leaders=[[(10, 20), (18, 20)]])
        self.assertFalse(network.inspect(linked, control, anchors)[1])

        # Two unrelated full names read like rows of one label even with
        # distinct, correctly registered dots and no overlap.
        sheet["labels"][1]["box"] = (20, 32, 70, 44)
        sheet["backings"][1] = (18, 31, 72, 45)
        anchors["B"] = (80, 38)
        self.assertFalse(network.inspect(dict(sheet, road_clearance="1"), control, anchors)[1])
        _, issues = network.inspect(sheet, control, anchors)
        self.assertEqual(len(issues), 1)
        self.assertIn("A / B stacked", issues[0])

    def test_exhausted_search_still_requires_v2_association_on_paper(self):
        task = agent_screen.protocol(True)[0]["maps"]["brook"]
        with patch("chart_chandler.renderers.print.network.VISIT_LIMIT", 1):
            spec, art, source = self.render(dict(task, road_clearance=True))
        manifest = atlas.read(art, "run.json")
        self.assertEqual(manifest["versions"]["stream_clearance_fallback"],
                         "1:preferred:limited:retained,2:preferred:limited:retained")
        report = atlas.inspect_atlas(spec, art, source)
        rows = {row["id"]: row for row in report["checks"]}
        for key in ("DEL-01", "PRT-02", "PRT-03", "GEO-02"):
            self.assertEqual(rows[key]["verdict"], "pass", rows[key])
        self.assertEqual(rows["LBL-01"]["verdict"], "fail")
        self.assertIn("Fern Steps text center", rows["LBL-01"]["observation"])
        self.assertIn("Fern Steps / Scree Fan stacked", rows["LBL-01"]["observation"])
        manifest["versions"].pop("road_clearance")
        save(art/"run.json", manifest)
        with self.assertRaisesRegex(ValueError, "road clearance version"):
            atlas.print_sheets(art, spec, 2)

    def test_retained_no_fit_still_checks_every_stop_on_paper(self):
        task = dict(
            audience="Walkers", purpose="Trace streams along the trail", geography={"source": "juniper-wash"},
            needs=["paper", "water", "large_type", "woodland", "monochrome"], page_budget=2,
            stream_clearance=True, road_clearance=True)
        # The same reviewed request fits with the new preferred placement.
        spec, art, source = self.render(task)
        report = atlas.inspect_atlas(spec, art, source)
        for row in report["checks"]:
            if row["id"] not in {"VIS-01", "RUN-01"}:
                self.assertEqual(row["verdict"], "pass", row)
        # Direct alternatives still cannot fit. All 11 names must reach QA.
        spec, art, source = self.render(task, repair={"placement": "alternates"})
        versions = atlas.read(art, "run.json")["versions"]
        self.assertEqual(versions["stream_clearance_fallback"], "1:alternates:no-fit:retained")
        sheets = atlas.layout(spec, art, 2)
        self.assertEqual([(len(s["symbols"]), len(s["labels"])) for s in sheets], [(6, 6), (5, 5)])
        self.assertEqual({label["size"] for s in sheets for label in s["labels"]}, {14})
        report = atlas.inspect_atlas(spec, art, source)
        self.assertFalse(report["accepted"])
        rows = {row["id"]: row for row in report["checks"]}
        for key in ("DEL-01", "GEO-02", "PRT-02"):
            self.assertEqual(rows[key]["verdict"], "pass", rows[key])
        self.assertEqual(rows["LBL-01"]["verdict"], "fail")
        self.assertIn("Raven Ridge / Rim Spur overlap", rows["LBL-01"]["observation"])
        self.assertIn("Raven Ridge covers a stream", rows["LBL-01"]["observation"])

    def test_network_ink_and_backgrounds_are_checked_inside_the_printed_map(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        spec, = drafts(propose(dict(task, road_clearance=True)), version="0.2")
        palette = spec["style"]["palette"]
        art = Path(self.enterContext(TemporaryDirectory()))

        save(art/"run.json", dict(versions=dict(road_clearance="2")))

        def probe(changed=None, alpha=1, mask=False):
            canvas = Canvas(str(art/"atlas.pdf"), pagesize=(450, 666))
            for name, color, weight in (("road casing", "ink", 2.3), ("road stroke", "road", 1.5),
                                        ("stream stroke", "stream", 1.1)):
                canvas.setLineWidth(weight)
                canvas.setStrokeColor(palette[color])
                canvas.setStrokeAlpha(alpha if name == changed else 1)
                canvas.line(100, 300, 200, 300)
            canvas.setFillColor(palette["paper"])
            # Paper under the key and scale is outside the map.
            canvas.rect(100, 60, 40, 14, stroke=0, fill=1)
            if mask:
                canvas.setFillAlpha(.86)
                canvas.rect(100, 300, 40, 14, stroke=0, fill=1)
            canvas.save()
            return atlas.print_sheets(art, spec, 1)[0]

        for name in ("road casing", "road stroke", "stream stroke"):
            sheet = probe(name, .9999)
            self.assertEqual(set(sheet["layers"]), {"road", "stream"})
            self.assertEqual(sheet["backings"], [])
            for alpha in (0, .998):
                with self.subTest(name=name, alpha=alpha), self.assertRaisesRegex(ValueError, "Changed " + name):
                    probe(name, alpha)
        with self.assertRaisesRegex(ValueError, "Unexpected label background"):
            network.inspect(probe(mask=True), dict(objects={}), {})

    def test_v3_requires_opaque_water_in_the_pdf(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        spec, = drafts(propose(dict(task, road_clearance=True)), version="0.2")
        art = Path(self.enterContext(TemporaryDirectory()))
        save(art/"run.json", dict(versions=dict(road_clearance="3")))
        for alpha in (1, .8, 0):
            canvas = Canvas(str(art/"atlas.pdf"), pagesize=(450, 666))
            canvas.setFillColor(spec["style"]["palette"]["water"])
            canvas.setFillAlpha(alpha)
            canvas.rect(100, 300, 40, 14, stroke=0, fill=1)
            canvas.save()
            if alpha == 1:
                sheet, = atlas.print_sheets(art, spec, 1)
                self.assertIn("water", sheet["layers"])
            else:
                with self.assertRaisesRegex(ValueError, "Changed open water fill"):
                    atlas.print_sheets(art, spec, 1)

    def test_v3_rejects_compound_water_but_preserves_separately_painted_lakes(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        spec, = drafts(propose(dict(task, road_clearance=True)), version="0.2")
        art = Path(self.enterContext(TemporaryDirectory()))
        save(art/"run.json", dict(versions=dict(road_clearance="3")))
        for mode in ("separate", "compound", "after-close"):
            for mixed in (False, True):
                canvas = Canvas(str(art/"atlas.pdf"), pagesize=(450, 666))
                canvas.setFillColor(spec["style"]["palette"]["water"])
                path = canvas.beginPath()
                if mixed:
                    path.rect(100, 300, 15, 20)
                else:
                    path.moveTo(100, 300)
                    path.lineTo(115, 310)
                    path.lineTo(100, 320)
                    path.close()
                if mode == "separate":
                    canvas.drawPath(path, stroke=0, fill=1)
                    path = canvas.beginPath()
                if mode != "after-close":
                    path.moveTo(130, 300)
                path.lineTo(145, 310)
                path.lineTo(130, 320)
                path.close()
                canvas.drawPath(path, stroke=0, fill=1)
                canvas.save()
                with self.subTest(mode=mode, mixed=mixed):
                    if mode != "separate":
                        with self.assertRaisesRegex(ValueError, "Compound open water fill"):
                            atlas.print_sheets(art, spec, 1)
                    else:
                        sheet, = atlas.print_sheets(art, spec, 1)
                        self.assertEqual(len(sheet["layers"]["water"]), 2)

    def test_v3_rejects_water_straddling_any_map_frame_edge(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        spec, = drafts(propose(dict(task, road_clearance=True)), version="0.2")
        art = Path(self.enterContext(TemporaryDirectory()))
        save(art/"run.json", dict(versions=dict(road_clearance="3")))
        # PDF coordinates run from (63, 106) to (405, 574) on this sheet.
        for x, y in ((100, 570), (100, 100), (60, 300), (400, 300)):
            canvas = Canvas(str(art/"atlas.pdf"), pagesize=(450, 666))
            canvas.setFillColor(spec["style"]["palette"]["water"])
            canvas.rect(x, y, 15, 20, stroke=0, fill=1)
            canvas.save()
            with self.subTest(x=x, y=y), self.assertRaisesRegex(ValueError, "water fill crosses map frame"):
                atlas.print_sheets(art, spec, 1)

    def test_sub_tolerance_pdf_shore_shift_counts_once_and_excludes_the_key(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        spec, = drafts(propose(dict(task, road_clearance=True)), version="0.2")
        art = Path(self.enterContext(TemporaryDirectory()))
        canvas = Canvas(str(art/"atlas.pdf"), pagesize=(450, 666))
        canvas.setFillColor(spec["style"]["palette"]["water"])
        # Sheet origin (63, 92) from the upper left. The key starts 38 pt below the frame.
        canvas.rect(100, 59, 13, 9, stroke=0, fill=1)
        path = canvas.beginPath()
        path.moveTo(114.96, 559)
        path.lineTo(123, 554)
        path.lineTo(114.96, 549)
        path.close()
        canvas.drawPath(path, stroke=0, fill=1)
        canvas.save()
        lake = Polygon([(52.04, 15), (60, 20), (52.04, 25)])
        backing = (18, 13, 52, 27)
        self.assertFalse(lake.intersects(box(*backing)))
        control = dict(stops={"rise": ("Rise", (8, 20))}, objects={"pond": ("water", lake)})
        for version in ("1", "2", "3", "4", "5"):
            save(art/"run.json", dict(versions=dict(road_clearance=version)))
            sheets = atlas.print_sheets(art, spec, 1)
            self.assertEqual(len(sheets), 1)
            sheet = sheets[0]
            self.assertEqual(len(sheet["layers"]["water"]), 1)
            ring = sheet["layers"]["water"][0]
            self.assertAlmostEqual(Polygon(ring).hausdorff_distance(lake), .08)
            sheet.update(labels=[dict(name="Rise", size=11, box=(20, 14, 50, 26))], backings=[backing],
                         symbols=[dict(box=(4, 16, 12, 24))])
            row = network.associations(sheet, control)["Rise"]
            self.assertGreater(row["water_backing_pt2"], 0)
            self.assertAlmostEqual(row["water_backing_pt2"], box(*backing).intersection(Polygon(ring)).area)
            m = network.measure(sheet, control)
            self.assertEqual((m["water_hits"], m["water_backings"]), (0, 1))
            issues = network.inspect(sheet, control, {"Rise": (8, 20)})[1]
            self.assertEqual(issues, ["Page 1: Rise covers open water"] if version in ("3", "4", "5") else [])

    def test_public_sheets_improve_on_experimental_placement(self):
        measurements = []
        stops = {}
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
            versions = atlas.read(art, "run.json")["versions"]
            self.assertNotIn("stream_clearance_fallback", versions)
            self.assertEqual(versions["road_clearance"], "5")
            for sheet, control in zip(sheets, controls, strict=True):
                m = network.measure(sheet, control)
                for key in ("road_hits", "stream_hits", "road_backings", "stream_backings",
                            "water_hits", "water_backings", "water_leaders"):
                    self.assertEqual(m[key], 0, (route, key, m))
                measurements.append(m)
                rows = network.associations(sheet, control)
                self.assertEqual(len(rows), m["labels"])
                for name, row in rows.items():
                    self.assertNotIn(name, stops)
                    stops[name] = row
                    self.assertFalse(row["stacked_with"], name)
                    self.assertGreater(row["center_margin_pt"], 0, name)
                    self.assertGreater(row["text_margin_pt"], 0, name)
                    self.assertEqual(len(row["row_center_margins_pt"]), row["lines"])
                    self.assertGreater(min(row["row_center_margins_pt"]), 0, name)
                    self.assertEqual(row["road_crossings"] + row["stream_crossings"], 0, name)
                    self.assertEqual(row["water_pt"], 0, name)
                    self.assertEqual(row["water_text_pt2"], 0, name)
                    self.assertEqual(row["water_backing_pt2"], 0, name)
                self.assertAlmostEqual(sum(r["leader_pt"] for r in rows.values()), m["leader_total_pt"])
            if route == "fork":
                manifest = atlas.read(art, "run.json")
                manifest["versions"]["road_clearance"] = "1"
                save(art/"run.json", manifest)
                with self.assertRaisesRegex(ValueError, "earlier placement"):
                    atlas.layout(spec, art, len(controls))

        for name in ("West Shelf", "Fern Ford"):
            self.assertGreater(stops[name]["margin_pt"], 0, name)
            self.assertLess(stops[name]["leader_pt"], 58, name)
            self.assertEqual(stops[name]["water_backing_pt2"], 0, name)
        self.assertEqual(stops["West Shelf"]["lines"], 2)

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
