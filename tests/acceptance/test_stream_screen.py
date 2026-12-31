"""A6 controls for stream-aware placement and critic localization. Never invoke a model."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from shapely.geometry import LineString

from chart_chandler.contracts import digest
from chart_chandler.evaluate import agent_screen as screen, agent_trials, atlas, planned, print_stages
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts

MODEL = dict(provider="ollama", name="offline-test", revision="a"*64)
GROUNDING = "printed-names-1"


class StreamScreen(TestCase):
    def setUp(self):
        self.tasks = screen.protocol(True)[0]["maps"]

    def test_frozen_references_are_identical_except_for_placement(self):
        self.assertEqual(screen.protocol(), agent_trials.protocol())
        self.assertEqual(screen.protocol(True)[1], "5c165e53bcb351df81b7c7babeed36197e1f0f571d018129b42084c4af037571")
        self.assertEqual(list(self.tasks), ["fork", "fork-reference", "brook", "brook-reference"])
        for key, slug, scale, size in [("fork", "alder-fork", 20000, 11), ("brook", "basalt-brook", 30000, 14)]:
            reference = self.tasks[key+"-reference"]
            self.assertNotIn("stream_clearance", reference)
            self.assertEqual(self.tasks[key], dict(reference, stream_clearance=True))
            for task in [reference, self.tasks[key]]:
                spec, = drafts(propose(task), version="0.2")
                binding = planned.binding(spec)
                self.assertEqual((binding["answers"]["geography"]["source"], binding["page_count"],
                                  binding["scale"], binding["label_pt"]), (slug, 2, scale, size))
                self.assertEqual(spec["medium"], "print")

    def test_schedules_and_proposals_cannot_switch_trials(self):
        runs = Path(self.enterContext(TemporaryDirectory()))
        original = screen.plan(MODEL)
        fresh = screen.plan(MODEL, fresh=True)
        self.assertEqual(len(screen.plan(MODEL, 3, fresh=True)["slots"]), 24)
        for key in ("version", "protocol_sha256", "slots"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                screen.score(fresh | {key: original[key]}, runs)
        proposal = {k: fresh[k] for k in ("model", "protocol_sha256", "repeats")}
        proposal.update(version="local-screen-2", max_cost_usd_per_job=0, grounding=GROUNDING,
                        roles=["critic", "repair"], max_calls_per_job=8, repairs=["alternates", "leaders"],
                        max_repairs=2, controls="matched rules", synthetic_only=True, publication=False,
                        specs={key: digest(task) for key, task in self.tasks.items()})
        report = screen.score(fresh, runs, proposal=proposal)
        self.assertEqual(report["coverage"]["planned"], 8)
        self.assertEqual(len(report["placement_pairs"]), 4)
        self.assertTrue(all(p["delta_stream_faults"] is None for p in report["placement_pairs"]))
        for changed in [dict(version="local-screen-1"), dict(protocol_sha256=original["protocol_sha256"]),
                        dict(grounding=None), dict(max_cost_usd_per_job=1), dict(specs={"fork": "a"*64}),
                        dict(max_calls_per_job=9), dict(publication=True), dict(synthetic_only=False)]:
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "local proposal"):
                screen.score(fresh, runs, proposal=proposal | changed)

    def test_clearance_policy_and_renderer_identity_are_independently_bound(self):
        task = self.tasks["fork"]
        spec, = drafts(propose(task), version="0.2")
        for change in (dict(medium="both"), dict(needs=["paper"]), dict(imprint="neutral"), dict(stream_review=True)):
            changed = deepcopy(spec)
            request = changed["reviewed_proposal"]
            request["answers"].update(change)
            request["answers_sha256"] = digest(request["answers"])
            changed["id"] = "planned-" + request["answers_sha256"] + "-print"
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Stream clearance"):
                planned.binding(changed)
        print_stages.check_versions(task, {"stream_clearance": "1"})
        for versions in ({}, {"stream_clearance": "0"}):
            with self.assertRaisesRegex(ValueError, "stream clearance"):
                print_stages.check_versions(task, versions)
        with self.assertRaisesRegex(ValueError, "Unrequested"):
            print_stages.check_versions(self.tasks["fork-reference"], {"stream_clearance": "1"})

    def test_fallbacks_require_an_opted_in_sheet_and_a_defined_outcome(self):
        versions = dict(stream_clearance="1", stream_clearance_fallback=(
            "1:preferred:no-clear-fit:relaxed,2:leaders:no-target-fit:retained"))
        print_stages.check_versions(self.tasks["fork"], versions)
        for note in ("", "3:preferred:limited:retained", "1:leaders:no-fit:relaxed", "1:preferred:no-target-fit:retained"):
            with self.assertRaisesRegex(ValueError, "Invalid stream clearance fallback"):
                print_stages.check_versions(self.tasks["fork"], dict(versions, stream_clearance_fallback=note))
        with self.assertRaisesRegex(ValueError, "Unrequested stream clearance fallback"):
            print_stages.check_versions(self.tasks["fork-reference"],
                                        dict(stream_clearance_fallback="1:preferred:limited:relaxed"))

    def test_printed_names_clear_the_measured_streams(self):
        from chart_chandler.workflow import stages

        # The ordinary Brook copy needs the first standard collision repair
        # before it can be reviewed. Check that candidate on the printed sheets.
        for case, task in self.tasks.items():
            with self.subTest(case=case), TemporaryDirectory() as tmp:
                spec, = drafts(propose(task), version="0.2")
                callbacks = stages(dict(hash="a"*64))
                folders = {stage: Path(tmp) / stage for stage in ("source", "design", "render")}
                for stage, path in folders.items():
                    path.mkdir()
                    kwargs = {}
                    if stage == "render" and case == "brook-reference":
                        kwargs["repair"] = dict(placement="alternates")
                    callbacks[stage](spec, folders, path, **kwargs)
                art = folders["render"]
                controls = atlas.controls(spec, art, folders["source"])
                sheets = atlas.layout(spec, art, len(controls))
                measured = [agent_trials.faults(page, control)
                            for page, control in zip(sheets, controls, strict=True)]
                self.assertEqual(len(measured), 2)
                if task.get("stream_clearance"):
                    self.assertEqual(measured, [set(), set()])
                else:
                    self.assertTrue(all(any(kind == "stream" for _, kind, _ in faults) for faults in measured))

    def test_exact_sheet_and_feature_at_one_em_boundary(self):
        control = dict(stops={"high": ("High Arch", (3, 0)), "low": ("Low Arch", (4, 5))},
                       objects={"brook": ("stream", LineString([(0, 10), (40, 10)]))})
        for size in (11, 14):
            for length in (size-.01, size, size+.01):
                sheet = dict(page=2, labels=[dict(name="High Arch", size=size, box=[0, 5, length, 15]),
                                             dict(name="Low Arch", size=size, box=[0, 21, 30, 35])])
                observed = agent_trials.faults(sheet, control)
                self.assertEqual(observed, {(2, "stream", ("high",))} if length > size else set())
        finding = dict(sheet=2, feature="high", verdict="concern")
        self.assertEqual(agent_trials.review_counts(observed, [finding])["faults_found"], 1)
        wrong = agent_trials.review_counts(observed, [dict(finding, feature="low")])
        self.assertEqual((wrong["wrong_targets"], wrong["missed_faults"]), (1, 1))
        self.assertEqual(agent_trials.review_counts(observed, [dict(finding, sheet=1)])["faults_found"], 0)

    def test_only_reviewed_sheets_count_as_localization_opportunities(self):
        issue = (1, "stream", ("high",))
        blocked = (1, "collision", ("high", "low"))
        attempts = [dict(faults=[blocked, issue]), dict(faults=[issue, (1, "stream", ("east",))]), dict(faults=[])]
        for item in attempts:
            item["pdf_sha256"] = digest(item)
        counts = Counter(sheets_reviewed=4, automatic_hits=1, faults_found=2)
        screen._opportunities(dict(attempts=attempts, counts=counts))
        self.assertEqual((counts["sheets_with_targets"], counts["sheets_without_targets"]), (1, 3))
        self.assertEqual((counts["critic_hits"], counts["critic_targets"]), (1, 2))
        cleared = dict(selected_attempt=2, attempts=attempts, treatment_sha256="test")
        control = dict(case="fork-reference", repeat=1, condition="rules", evidence=dict(cleared, selected_attempt=1))
        trial = dict(control, case="fork", evidence=cleared)
        pair, = screen._placements([trial, control], self.tasks)
        self.assertEqual((pair["delta_unresolved_faults"], pair["delta_stream_faults"]), (-2, -2))

        for rows, tasks in [([trial], self.tasks), ([trial, control], {"fork": self.tasks["fork"]})]:
            with self.assertRaisesRegex(ValueError, "Missing reference"):
                list(screen._placements(rows, tasks))

    def test_unchanged_repairs_are_reported_without_returning_the_budget(self):
        for critic in (True, False):
            for hashes, unchanged in (("aaa", 2), ("abb", 1), ("aba", 0), ("a", 0)):
                attempts = [dict(pdf_sha256=h*64, faults=[]) for h in hashes]
                counts = Counter(repairs=len(attempts)-1, sheets_reviewed=2*len(attempts))
                screen._opportunities(dict(attempts=attempts, counts=counts), critic=critic)
                self.assertEqual(counts["repairs"], len(attempts)-1)
                self.assertEqual(counts["unchanged_repairs"], unchanged)
                self.assertEqual("critic_targets" in counts, critic)

    @staticmethod
    def advice(role, inputs, answer):
        request = dict(role=role, input=inputs, image_sha256="b"*64 if role == "critic" else None)
        entry = dict(model=dict(MODEL, grounding=GROUNDING), request=request, request_sha256=digest(request),
                     answer=answer, answer_sha256=digest(answer))
        turn = dict(role=role, sheet=inputs.get("sheet"), model=MODEL, image_sha256=request["image_sha256"],
                    request_sha256=digest(request), answer_sha256=digest(answer))
        return entry, turn

    def test_stop_name_and_sheet_are_exact_across_the_whole_route(self):
        controls = [dict(stops={"bend": ("Bend", ()), "run": ("Beech Run", ())}),
                    dict(stops={"east": ("East Bend", ())})]
        concern = dict(verdict="concern", feature="bend", location="Bend, sheet #01",
                       observation="Inspect this name", remedy="Move the label", uncertainty="Low")
        other = dict(concern, feature="east", location="Near EAST BEND, page 2")

        def check(first, second=other):
            critique, turns = zip(self.advice("critic", {"sheet": 1}, first),
                                  self.advice("critic", {"sheet": 2}, second), strict=True)
            record = dict(turns=turns, findings=[dict(first, sheet=1), dict(second, sheet=2)], decision=None)
            agent_trials._grounded(record, list(critique), [], controls, GROUNDING)

        check(concern)
        check(dict(concern, feature="route", location="Lower left"))
        check(dict(concern, location='At "Bend", page 1'))
        for text in ("East Bend", "Bendigo", "HorseshoeBend", "Bend's Ford", "Bend’s Ford", "Bend-Over", "Big-Bend"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "does not name"):
                check(dict(concern, location=text))
        for change in (dict(observation="East Bend"), dict(remedy="Move Beech Run"),
                       dict(uncertainty="Could be East Bend")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Conflicting"):
                check(concern | change)
        for feature in ("route", "sheet", "legend", "title"):
            with self.subTest(feature=feature), self.assertRaisesRegex(ValueError, "General finding"):
                check(dict(concern, feature=feature))
        for change in (dict(remedy="See PAGE 02"), dict(uncertainty="sheet #2")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Wrong sheet"):
                check(concern | change)
        for verdict in ("clear", "abstain"):
            check(dict(concern, feature=None, verdict=verdict, location="East Bend on page 2"))

    def test_critic_and_repair_require_matching_grounded_advice(self):
        controls = [dict(stops={"high": ("High Arch", (3, 0))})]
        answer = dict(verdict="concern", feature="high", location="High Arch", observation="Test",
                      remedy="Move", uncertainty="Low")
        critique, first = self.advice("critic", dict(sheet=1), answer)
        choice, second = self.advice("repair", {}, dict(action="alternates"))
        record = dict(turns=[first, second], findings=[dict(critique["answer"], sheet=1)], decision=choice["answer"])
        agent_trials._grounded(record, [critique], [choice], controls, GROUNDING)
        for entry in [critique, choice]:
            entry["model"].pop("grounding")
            with self.assertRaisesRegex(ValueError, "grounded turn"):
                agent_trials._grounded(record, [critique], [choice], controls, GROUNDING)
            entry["model"]["grounding"] = GROUNDING
        with self.assertRaisesRegex(ValueError, "Off-sheet"):
            agent_trials._grounded(record, [critique], [choice], [dict(stops={})], GROUNDING)
        with self.assertRaisesRegex(ValueError, "does not name"):
            agent_trials._grounded(record, [critique], [choice], [dict(stops={"high": ("Low Arch", ())})], GROUNDING)
        record["findings"][0]["feature"] = "low"
        with self.assertRaisesRegex(ValueError, "changed"):
            agent_trials._grounded(record, [critique], [choice], controls, GROUNDING)
