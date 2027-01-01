"""Offline exercise of uncued prompts, free-text coding and replay."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import digest
from scripts import critic_holdout as packets, judgment_codes as codes, judgment_holdout as screen


class BlindCoding(TestCase):
    def setUp(self):
        self.records = [
            dict(id="a", sha256="a" * 64, reply=dict(verdict="concern", feature="Fir", observation="Fir is pale.")),
            dict(id="b", sha256="b" * 64, reply=dict(verdict="concern", feature=None, observation="Two lines merge.")),
            dict(id="c", sha256="c" * 64, reply=dict(verdict="clear", feature=None, observation="Easy trip.")),
        ]
        self.codes = [dict(id=digest(row), kind=kind) for row, kind in zip(self.records[:2], ("contrast", "other"))]

    def test_mask_excludes_key_and_packet_fields(self):
        notes = codes.mask(self.records)
        self.assertEqual(len(notes), 2)
        for note in notes:
            self.assertEqual(note.keys(), {"id", "feature", "observation"})
        self.assertEqual(codes.mask(self.records[::-1]), notes)
        report = codes.combine(self.records, self.codes, self.codes[::-1])
        self.assertEqual(report["disagreements"], [])
        self.assertEqual([a["kind"] for a in report["answers"]], ["contrast", "other", None])
        self.assertIsNone(report["answers"][1]["feature"])

    def test_disagreement_never_credits_the_diagnosis(self):
        second = [dict(self.codes[0], kind="association"), self.codes[1]]
        report = codes.combine(self.records, self.codes, second)
        self.assertEqual(report["disagreements"], [digest(self.records[0])])
        self.assertEqual(report["answers"][0]["kind"], "unresolved")
        self.assertEqual(report["answers"][0]["feature"], "Fir")

    def test_conflicting_diagnoses_are_distinct_from_agreement_on_other(self):
        second = [dict(self.codes[0], kind="association"), self.codes[1]]
        result = codes.combine(self.records, self.codes, second)
        self.assertEqual([a["kind"] for a in result["answers"]], ["unresolved", "other", None])
        with self.assertRaisesRegex(ValueError, "category"):
            codes.combine(self.records, self.codes, [dict(self.codes[0], kind="unresolved"), self.codes[1]])

    def test_incomplete_duplicate_unknown_or_stale_codes(self):
        for bad in ([], self.codes[:1], self.codes * 2, [dict(c, kind="spelling") for c in self.codes]):
            with self.assertRaises(ValueError):
                codes.combine(self.records, self.codes, bad)
        self.records[0]["reply"]["observation"] = "Actually, the road."
        with self.assertRaises(ValueError):
            codes.combine(self.records, self.codes, self.codes)

    def test_offline_coding_commands_keep_separate_inputs(self):
        with TemporaryDirectory() as tmp:
            records, first, second = (Path(tmp) / name for name in ("raw", "a", "b"))
            records.write_text(json.dumps(self.records))
            first.write_text(json.dumps(self.codes))
            second.write_text(json.dumps(self.codes[::-1]))
            for args, expected in [
                ([], codes.mask(self.records)),
                (["--combine", first, second], codes.combine(self.records, self.codes, self.codes[::-1])),
            ]:
                with patch.object(sys, "argv", list(map(str, ["code", records, *args]))), redirect_stdout(StringIO()) as out:
                    codes.main()
                self.assertEqual(json.loads(out.getvalue()), expected)
            with (patch.object(sys, "argv", ["code", str(records), "--combine", str(first), str(first)]),
                  patch.object(sys, "stderr", StringIO()), self.assertRaises(SystemExit)):
                codes.main()

    def test_no_repair_of_invalid_or_unstructured_answers(self):
        for reply in (None, {}, dict(self.records[2]["reply"], feature="Fir"),
                      dict(self.records[0]["reply"], kind="association"),
                      dict(self.records[0]["reply"], observation="  ")):
            rows = [dict(self.records[0], reply=reply)]
            self.assertIsNone(codes.combine(rows, [], [])["answers"][0]["verdict"])


class JudgmentPackets(TestCase):
    def test_extreme_seed_still_has_six_distinct_slots(self):
        with patch.object(screen, "digest", return_value="f" * 64):
            seeds = {seed for seed, _, _ in screen.plan("test", False)}
        self.assertEqual({int(s, 16) % 6 for s in seeds}, set(range(6)))
        self.assertTrue(all(len(s) == 64 for s in seeds))

    def test_no_cues_or_choices_on_any_sheet(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "trial"
            pin, reference = packets.build(root, screen=screen.JUDGMENT)
            self.assertFalse((root / "index.html").exists())
            requests = [packets.read(p)["request"] for p in root.glob("[AB]/*/question.json")]
            self.assertEqual(len(requests), 24)
            self.assertEqual(len(set(map(digest, requests))), 1)
            req = requests[0]
            self.assertEqual(req["input"], {"task": screen.TASK})
            self.assertEqual(req["schema"]["properties"].keys(), {"observation", "feature", "verdict"})
            self.assertNotIn("enum", req["schema"]["properties"]["feature"])
            for hint in ("associat", "contrast", "lighter", "nearest", "placement", "legibil",
                         "label", "marker", "control", "pair", "coordinates"):
                self.assertNotIn(hint, str(req).lower())
            self.assertEqual(reference["pairs"]["correct"], 12)
            rows = packets.read(root / "private/key.json")
            for side in ("A", "B"):
                groups = Counter((r["family"], r["kind"]) for r in rows if (root / side / r["id"]).is_dir())
                for family in ("transit", "ferry", "hike"):
                    self.assertEqual([groups[family, k] for k in ("association", "contrast", None)], [1, 1, 2])
            baseline = packets.read(root / "private/automatic.json")
            self.assertEqual(packets.grade(root, pin, baseline, screen=screen.JUDGMENT)["report"], reference)

    def test_practice_cannot_pass_and_source_changes_break_the_pin(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "practice"
            pin, report = packets.build(root, screen=screen.JUDGMENT, practice=True)
            self.assertFalse(report["screen"]["criteria_met"])
            self.assertEqual((root / "index.html").read_text().count("<section>"), 6)
            for module in (screen, packets, codes, screen.JUDGMENT.inspector):
                with patch.object(module, "__file__", __file__), self.assertRaisesRegex(ValueError, "Scorer"):
                    packets.check(root, pin, screen=screen.JUDGMENT)

    def test_missing_sheet_changed_prompt_and_wrong_side_fail_closed(self):
        secret = screen.JUDGMENT.practice_seed
        cases = list(packets._cases(secret, True, screen.JUDGMENT))
        with self.assertRaisesRegex(ValueError, "Missing"):
            screen.verify_set(cases[:-1], True, secret)
        side, row, packet, png, pdf = cases[0]
        with self.assertRaisesRegex(ValueError, "prompt"):
            screen.verify_set([(side, row, dict(packet, request={}), png, pdf)], True, secret)
        with self.assertRaisesRegex(ValueError, "position"):
            screen.verify_set([cases[0], cases[0]], True, secret)
