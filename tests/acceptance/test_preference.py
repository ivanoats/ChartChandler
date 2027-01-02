"""A6. Invented packet and responses independent of the reader and printer."""
from math import isfinite
from unittest import TestCase

from chart_chandler.contracts import digest
from chart_chandler.evaluate.preference import score


def _pin(key, export):
    public = []
    for pair in key["pairs"]:
        item = {name: pair[name] for name in ("id", "task", "audience", "views")}
        item[pair["challenger"]] = pair["alternative"]["pages"]
        item[{"left": "right", "right": "left"}[pair["challenger"]]] = pair["baseline"]["pages"]
        public.append(item)
    key["study"] = export["study"] = digest(dict(version="preference-1", pairs=public))


def _assignment(*choices):
    key = dict(version="preference-1", mode="clearance", pairs=[])
    export = dict(version="preference-1", responses=[])
    for i, choice in enumerate(choices):
        metrics = dict(labels=8, stream_hits=2, road_hits=0, water_hits=0, leaders=3,
                       leader_total_pt=22.5, stream_crossings=1, road_crossings=1)
        # A shared overview is legitimate when only the detail sheet changed.
        overview = digest(["overview", i])
        original = dict(candidate=digest(["a", i]), pages=[overview, digest(["old", i])],
                        metrics=metrics)
        revised = dict(candidate=digest(["b", i]), pages=[overview, digest(["new", i])],
                       metrics=dict(metrics, stream_hits=0, road_hits=1, leader_total_pt=24))
        views = dict(left=[dict(top=0, description="Overview of the path along the river"),
                           dict(top=.12, description="Path and ford with a label east of the bend")],
                     right=[dict(top=0, description="Overview of the path along the river"),
                            dict(top=.25, description="Path and ford with a label west of the bend")])
        pair = dict(id=f"{i:024x}", task="Trace the path to the ford", audience="Walkers", views=views,
                    challenger="right" if i % 2 else "left", baseline=original, alternative=revised)
        key["pairs"].append(pair)
        export["responses"].append(dict(id=pair["id"], note="", choice=choice,
                                        pages=[2, 1] if choice else [], active_ms=100 * i))
    _pin(key, export)
    return key, export


class Preference(TestCase):
    def test_position_and_assignment_are_distinct_and_metrics_never_vote(self):
        key, export = _assignment("left", "left", "tie", "unsure", "neither", "right")
        export["responses"][0]["note"] = "Easier to read near the café"
        report = score(key, export)
        self.assertTrue(report["advisory_only"])
        self.assertTrue(report["complete"])
        self.assertNotIn("accepted", report)
        self.assertNotIn("winner", report)
        self.assertEqual(report["responses_sha256"], digest(export))
        self.assertEqual(report["positions"], dict(left=2, right=1))
        self.assertEqual(report["counts"], dict(alternative=2, baseline=1, tie=1, neither=1, unsure=1))
        self.assertEqual(report["decisive"], 3)
        self.assertEqual(report["alternative_share_of_decisive"], 2/3)
        self.assertEqual((report["active_ms"], report["median_active_ms"]), (1500, 250))
        self.assertEqual([p["outcome"] for p in report["pairs"]],
                         ["alternative", "baseline", "tie", "unsure", "neither", "alternative"])
        first = report["pairs"][0]
        self.assertEqual(first["note"], export["responses"][0]["note"])
        self.assertEqual(first["alternative_position"], "left")
        self.assertEqual(first["baseline"], key["pairs"][0]["baseline"])
        self.assertEqual(first["alternative"], key["pairs"][0]["alternative"])
        self.assertEqual(first["delta"], dict(labels=0, stream_hits=-2, road_hits=1, water_hits=0,
                                              leaders=0, leader_total_pt=1.5, stream_crossings=0,
                                              road_crossings=0))
        first["baseline"]["pages"].clear()
        self.assertEqual(score(key, export)["counts"], report["counts"])

    def test_complete_reports_explain_the_comparison_and_limits(self):
        for mode, phrases in (("clearance", ("final proofs", "already include repairs")),
                              ("design", ("first offer for each brief", "never compared directly")),
                              ("repair", ("first proof flagged for repair", "final proof"))):
            with self.subTest(mode=mode):
                key, export = _assignment("right")
                report = score(dict(key, mode=mode), export)
                for phrase in phrases:
                    self.assertIn(phrase, report["mode_note"])
                self.assertIn("approximate per pair", report["timing_note"])
                self.assertIn("note taking", report["timing_note"])
                self.assertIn("only this reader's decisive choices", report["share_note"])
                self.assertIn("not independent", report["share_note"])

    def test_round_only_the_difference_in_leader_length(self):
        key, export = _assignment("left")
        pair = key["pairs"][0]
        pair["baseline"]["metrics"]["leader_total_pt"] = 22.511249
        pair["alternative"]["metrics"]["leader_total_pt"] = 21.111151
        detail = score(key, export)["pairs"][0]
        self.assertEqual(detail["delta"]["leader_total_pt"], -1.4001)
        self.assertEqual(detail["baseline"]["metrics"]["leader_total_pt"], 22.511249)
        self.assertEqual(detail["alternative"]["metrics"]["leader_total_pt"], 21.111151)

    def test_non_choices_have_no_decisive_share(self):
        key, export = _assignment("unsure", "tie", "neither")
        key["mode"] = "design"
        report = score(key, export)
        self.assertEqual(report["mode"], "design")
        self.assertEqual(report["decisive"], 0)
        self.assertIsNone(report["alternative_share_of_decisive"])
        self.assertEqual(report["counts"], dict(alternative=0, baseline=0, tie=1, neither=1, unsure=1))

    def test_partial_and_empty_have_progress_only(self):
        key, export = _assignment(None, None)
        export["responses"][1].update(note="Unfinished", pages=[1])
        for n in (0, 1):
            self.assertEqual(score(key, export), dict(
                version="preference-1", study=key["study"], responses_sha256=digest(export),
                complete=False, advisory_only=True, assigned=2, answered=n, unanswered=2-n,
                active_ms=100))
            export["responses"][0].update(choice="right", pages=[1, 2])

    def test_only_one_ordered_row_per_assignment_including_blanks(self):
        key, export = _assignment(None, "left")
        rows = export["responses"]
        for bad in ([], rows[1:], rows[::-1], [rows[0], rows[0]], rows + rows, None, [None, None]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                score(key, dict(export, responses=bad))
        for update in (dict(version="old"), dict(study="a"*64), dict(unblind=True)):
            with self.subTest(update=update), self.assertRaises(ValueError):
                score(key, export | update)

    def test_strict_response_fields_and_ranges(self):
        key, export = _assignment("left")
        row = export["responses"][0]
        row.update(active_ms=86_400_000, note="a"*1000)
        self.assertTrue(score(key, export)["complete"])
        invalid = dict(active_ms=[True, 5.0, -1, 86_400_001, None], note=[None, "x"*1001, "\ud800"],
                       choice=["", False, "alternative", ["left"]], challenger=["right"],
                       pages=[None, [1, 1], [1, 2, 3], [True, 2], [1.0, 2], [0, 1], [[], 2]])
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    score(key, dict(export, responses=[row | {field: value}]))
        for choice in ("left", "right", "tie", "neither", "unsure"):
            with self.subTest(choice=choice), self.assertRaises(ValueError):
                score(key, dict(export, responses=[dict(row, choice=choice, pages=[1])]))

    def test_public_digest_binds_task_sheets_and_side_order(self):
        for change in ("task", "audience", "sheet", "side", "order"):
            key, export = _assignment("right", "left")
            pair = key["pairs"][0]
            if change == "side":
                pair["challenger"], key["pairs"][1]["challenger"] = "right", "left"
            elif change == "sheet":
                pair["alternative"]["pages"].reverse()
            elif change == "order":
                key["pairs"].reverse()
                export["responses"].reverse()
            else:
                pair[change] += "!"
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Presentation"):
                score(key, export)

    def test_public_digest_binds_frame_origins_and_descriptions_by_side_and_sheet(self):
        for change in ("top", "description", "side", "order"):
            key, export = _assignment("left")
            views = key["pairs"][0]["views"]
            if change == "side":
                views["left"], views["right"] = views["right"], views["left"]
            elif change == "order":
                views["left"].reverse()
            elif change == "top":
                views["right"][1]["top"] = .5
            else:
                views["left"][0]["description"] += " and its tributary"
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Presentation"):
                score(key, export)

    def test_invalid_views_rejected_even_with_fresh_digest(self):
        key, export = _assignment(None)
        pair = key["pairs"][0]
        views = pair.pop("views")
        with self.assertRaises(ValueError):
            score(key, export)
        for bad in (None, {}, dict(left=views["left"]), dict(views, extra=[]),
                    dict(views, left=None), dict(views, right=views["right"][:1]),
                    dict(views, right=views["right"] + views["right"])):
            pair["views"] = bad
            _pin(key, export)
            with self.subTest(views=bad), self.assertRaises(ValueError):
                score(key, export)
        pair["views"] = views
        for bad in (None, {}, dict(top=.25), dict(description="Ford"),
                    dict(top=0, description="Ford", extra=True)):
            views["right"][1] = bad
            _pin(key, export)
            with self.subTest(sheet=bad), self.assertRaises(ValueError):
                score(key, export)
        for field, values in (("top", (False, True, "0", None, -0.01, 1, 2, [], float("nan"), float("inf"))),
                              ("description", ("", " \n", False, 5, None, []))):
            for value in values:
                views["right"][1] = dict(top=0, description="Ford") | {field: value}
                # Non-finite numbers have no canonical digest.
                if not isinstance(value, float) or isfinite(value):
                    _pin(key, export)
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, "sheet"):
                    score(key, export)

    def test_unbalanced_or_repeated_pair_rejected_even_with_fresh_digest(self):
        key, export = _assignment("left", "right")
        self.assertEqual(len(key["pairs"]), 2)
        a = key["pairs"][0]
        b = key["pairs"][1]
        b["baseline"] = a["baseline"]
        _pin(key, export)
        self.assertTrue(score(key, export)["complete"])  # Reusing a single map is fine.
        b["baseline"] = dict(a["baseline"], pages=[digest(1), digest(2)])
        _pin(key, export)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            score(key, export)
        b["baseline"] = a["baseline"]
        b["challenger"] = "left"
        _pin(key, export)
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            score(key, export)
        b["challenger"] = "right"
        b["alternative"] = a["alternative"]
        _pin(key, export)
        with self.assertRaisesRegex(ValueError, "Repeated pair"):
            score(key, export)

    def test_bad_key_rejected_before_even_partial_results(self):
        for field, value in (("leaders", True), ("water_hits", -1), ("road_crossings", 1.0),
                             ("leader_total_pt", float("nan")), ("leader_total_pt", float("inf")),
                             ("leader_total_pt", -0.01), ("leader_total_pt", False), ("labels", 9),
                             ("label_qa", 1)):
            key, export = _assignment(None)
            key["pairs"][0]["alternative"]["metrics"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                score(key, export)
        for change in ("same_content", "same_candidate", "sheet_count", "invalid_hash", "duplicate_id"):
            key, export = _assignment(None, None)
            self.assertEqual(len(key["pairs"]), 2)
            a = key["pairs"][0]
            b = key["pairs"][1]
            if change == "same_content":
                a["alternative"]["pages"] = a["baseline"]["pages"]
            elif change == "same_candidate":
                a["alternative"]["candidate"] = a["baseline"]["candidate"]
            elif change == "sheet_count":
                a["baseline"]["pages"].pop()
            elif change == "duplicate_id":
                b["id"] = export["responses"][1]["id"] = a["id"]
            else:
                a["alternative"]["pages"][0] = "z"*64
            _pin(key, export)
            with self.subTest(change=change), self.assertRaises(ValueError):
                score(key, export)

    def test_empty_or_unknown_study_and_malformed_key(self):
        with self.assertRaises(ValueError):
            score(*_assignment())
        key, export = _assignment(None)
        for update in (dict(version="old"), dict(mode="unknown"), dict(pairs=""), dict(study=None)):
            with self.subTest(update=update), self.assertRaises(ValueError):
                score(key | update, export)
        pair = key["pairs"][0]
        for update in (dict(task=" "), dict(audience=[]), dict(challenger=1), dict(baseline=None),
                       dict(alternative=dict(pair["alternative"], pages=[]))):
            with self.subTest(update=update), self.assertRaises(ValueError):
                score(dict(key, pairs=[pair | update]), export)
