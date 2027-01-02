"""A6. Independent stops, treatment schedule and invented responses."""
from copy import deepcopy
from unittest import TestCase

from chart_chandler.evaluate.skill_study import score, tasks

_SCENES = [
    dict(id="sorrel", stops=[
        ["Pike Mill", 114, 551], ["Wren Hall", 288, 394], ["Clay Gate", 480, 457],
        ["Sloe Farm", 557, 246], ["Newbridge", 733, 312], ["Willow Inn", 862, 132], ["Elm Bank", 1083, 229],
    ]),
    dict(id="tern", stops=[
        ["Harbor End", 936, 546], ["Crab Pier", 685, 496], ["Lily Point", 443, 585],
        ["Fox Spit", 235, 461], ["Ibis Quay", 303, 238], ["Gull Head", 567, 144], ["Saltern", 803, 261],
    ]),
    dict(id="topaz", stops=[
        ["Moss Lodge", 831, 107], ["Ox Pass", 576, 180], ["East Fold", 953, 303],
        ["Cairn Hollow", 626, 377], ["Black Tor", 227, 276], ["Goat Spur", 390, 488], ["Sage Hut", 744, 592],
    ]),
    dict(id="morrow", stops=[
        ["Pine Fort", 148, 207], ["Lock House", 344, 343], ["Rose Weir", 233, 555],
        ["Bell Dock", 533, 492], ["Sawpit", 723, 225], ["Tide Park", 928, 402], ["North Bluff", 1077, 138],
    ]),
]


def _fixture():
    questions = tasks(_SCENES)
    key = dict(version="skill-study-1", kind="rehearsal", readers=[])
    exports = []
    for i in range(16):
        reading = i < 8
        study = f"{100+i:024x}"
        trials, answers = [], []
        for pos in range(4):
            case = _SCENES[(i + pos) % 4]["id"]
            guided = (pos + i // 4) % 2 == 0
            trial = dict(id=f"{4*i+pos:024x}", case=case, identical=case == "tern")
            if reading:
                trial.update(deepcopy(questions[case]), guided="single" if guided else None)
                choice = trial["answer"] if guided else "unsure"
            else:
                trial.update(task="Choose a map", answer=None, choices=[], guided="left" if guided else "right")
                choice = "left"
            trials.append(trial)
            answers.append(dict(id=trial["id"], choice=choice, ms=400 if guided else 700))
        packet = f"{100+i:064x}"
        key["readers"].append(dict(study=study, mode="reading" if reading else "preference",
                                   trials=trials, packet_sha256=packet))
        exports.append(dict(version=key["version"], study=study, answers=answers, packet_sha256=packet))
    return key, exports


class SkillStudy(TestCase):
    def test_geographic_answers_and_frozen_facts(self):
        questions = tasks(_SCENES[::-1])
        for scene in _SCENES:
            task = questions[scene["id"]]
            stops = scene["stops"]
            if "north" in task["task"]:
                ranks = sorted((y, name) for name, _, y in stops if name in task["choices"])
                self.assertEqual(len(ranks), 4)
                self.assertLess(ranks[0][0], ranks[1][0])
                self.assertEqual(task["answer"], ranks[0][1])
            else:
                start, direction = ("Ox Pass", 1) if scene["id"] == "topaz" else ("Bell Dock", -1)
                names = [row[0] for row in stops]
                self.assertIn(names[-1 if direction == 1 else 0], task["task"])
                self.assertIn(start, task["task"])
                self.assertEqual(names[names.index(start) + direction], task["answer"])
        changed = deepcopy(_SCENES)
        changed[0]["stops"][0][2] = 5
        for invalid in (changed, changed[:3], [dict(id=[], stops=[])] * 4):
            self.assertRaises(ValueError, tasks, invalid)

    def test_incomplete_roster_never_unblinds_even_a_complete_cohort(self):
        key, files = _fixture()
        files[-1]["answers"].pop()
        for subset, n in (([], 0), (files[:8], 32), (files, 63)):
            self.assertEqual(score(key, subset), dict(
                version="skill-study-1", kind="rehearsal", advisory_only=True, complete=False, slots=16,
                submitted=len(subset), finished=n // 4, answered=n, total=64))

    def test_distinct_outcomes_and_identical_pair_control(self):
        key, files = _fixture()
        files[0]["answers"][0]["choice"] = "Sloe Farm"
        report = score(key, files)
        self.assertEqual(report, score(key, files[::-1]))
        self.assertTrue(report["complete"] and report["advisory_only"])
        self.assertNotIn("winner", report)
        reading = report["reading"]["overall"]
        self.assertEqual(reading["guided"], dict(total=16, correct=15, incorrect=1, unsure=0,
                                                accuracy=15/16, median_ms=400, median_correct_ms=400))
        self.assertEqual(reading["control"]["unsure"], 16)
        self.assertIsNone(reading["control"]["median_correct_ms"])
        self.assertEqual((reading["accuracy_difference"], reading["median_ms_difference"]), (15/16, -300))
        self.assertEqual(report["reading"]["by_reader"][files[0]["study"]]["accuracy_difference"], .5)
        distinct = report["reading"]["overall_nonidentical"]
        self.assertEqual((distinct["guided"]["total"], distinct["control"]["total"]), (12, 12))
        self.assertEqual(distinct["accuracy_difference"], 11/12)
        self.assertEqual(distinct["median_ms_difference"], -300)
        self.assertNotIn("overall_nonidentical", report["preference"])
        preference = report["preference"]["overall"]
        self.assertEqual((preference["left"], preference["right"], preference["identical_pairs"]["left"]), (32, 0, 8))
        self.assertEqual((preference["guided"], preference["control"], preference["decisive"]), (12, 12, 24))
        self.assertEqual(preference["guided_share_of_decisive"], .5)
        self.assertTrue(report["preference"]["by_case"]["tern"]["identical"])
        self.assertIsNone(report["preference"]["by_case"]["tern"]["guided_share_of_decisive"])
        for response in files[8:]:
            for answer, value in zip(response["answers"], ["equal", "neither", "unsure", "neither"], strict=True):
                answer["choice"] = value
        neutral = score(key, files)["preference"]["overall"]
        self.assertEqual((neutral["equal"], neutral["neither"], neutral["unsure"]), (8, 16, 8))
        self.assertIsNone(neutral["guided_share_of_decisive"])

    def test_identical_maps_cannot_establish_a_treatment_difference(self):
        key, files = _fixture()
        for reader in key["readers"]:
            for trial in reader["trials"]:
                trial["identical"] = True
        result = score(key, files)
        self.assertEqual(result["reading"]["overall"]["accuracy_difference"], 1)
        self.assertIsNone(result["reading"]["overall_nonidentical"])
        self.assertTrue(all(case["identical"] for case in result["reading"]["by_case"].values()))
        self.assertTrue(any("no treatment difference" in note for note in result["limitations"]))
        self.assertEqual(result["preference"]["overall"]["decisive"], 0)

    def test_require_the_assigned_packet_even_for_partial_responses(self):
        key, files = _fixture()
        files[0]["answers"] = []
        wrong = dict(files[0], packet_sha256=files[1]["packet_sha256"])
        self.assertRaisesRegex(ValueError, "assigned packet", score, key, [wrong])
        for invalid in (None, [], "0"*63, "x"*64):
            bad = deepcopy(key)
            bad["readers"][0]["packet_sha256"] = invalid
            self.assertRaises(ValueError, score, bad, [])
            self.assertRaises(ValueError, score, key, [dict(files[0], packet_sha256=invalid)])
        del files[0]["packet_sha256"]
        self.assertRaises(ValueError, score, key, files)
        del key["readers"][0]["packet_sha256"]
        self.assertRaises(ValueError, score, key, [])

    def test_reject_invalid_exports_before_disclosure(self):
        key, files = _fixture()
        row = files[0]["answers"][0]
        for bad in (dict(row, ms=-1), dict(row, ms=True), dict(row, ms=86_400_001), dict(row, choice="left"),
                    dict(row, extra=True), dict(row, id=files[1]["answers"][0]["id"])):
            self.assertRaises(ValueError, score, key, [dict(files[0], answers=[bad])])
        for bad in (None, [files[0], files[0]], [dict(files[0], study="a"*24)], [dict(files[0], version="other")],
                    [dict(files[0], answers=[row]*5)], [dict(files[0], answers=[row, row])],
                    [dict(files[0], answers=files[0]["answers"][::-1])]):
            self.assertRaises(ValueError, score, key, bad)

    def test_reject_changed_schedule_or_truth(self):
        key, _ = _fixture()
        self.assertRaises(ValueError, score, dict(key, readers=[]), [])
        self.assertRaises(ValueError, score, dict(key, kind="approved"), [])
        for index, change in [(0, dict(choices=["X"])), (0, dict(case="elsewhere")), (0, dict(answer="Sloe Farm")),
                              (0, dict(guided="left")), (0, dict(guided=None)), (8, dict(answer="left")),
                              (8, dict(identical=True)), (0, dict(id="0"*23+"1"))]:
            bad = deepcopy(key)
            bad["readers"][index]["trials"][0].update(change)
            self.assertRaises(ValueError, score, bad, [])
        bad = deepcopy(key)
        bad["readers"][0]["trials"][0]["choices"].reverse()
        self.assertRaisesRegex(ValueError, "Inconsistent matched trials", score, bad, [])
        bad = deepcopy(key)
        bad["readers"][8]["trials"][0]["case"] = "topaz"
        self.assertRaisesRegex(ValueError, "Unbalanced reader", score, bad, [])
        bad = deepcopy(key)
        bad["readers"][4]["study"] = bad["readers"][0]["study"]
        self.assertRaises(ValueError, score, bad, [])
        bad = deepcopy(key)
        for trial in bad["readers"][4]["trials"]:
            trial["guided"] = None if trial["guided"] else "single"
        self.assertRaises(ValueError, score, bad, [])
