"""Offline packet and replay checks. No critic or provider access."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import digest, digest_bytes
from scripts import critic_holdout as packets
from scripts.visual_holdout import VISUAL, decode


class VisualPackets(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "set"

    def test_unbalanced_schedules_are_rejected_before_printing(self):
        for count in (0, -2, 1, 7, 6.0):
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "positive even"):
                replace(VISUAL, scorer=SimpleNamespace(MIN_PAIRS=count))

    def test_full_assignment_splits_twins_and_never_sends_geometry(self):
        with patch.object(packets, "token_hex", return_value="d" * 64):
            pin, _ = packets.build(self.root, screen=VISUAL)
        self.assertFalse((self.root / "index.html").exists())
        key = packets.read(self.root / "private/key.json")
        by_side = {}
        for side in ("A", "B"):
            members = [r for r in key if (self.root / side / r["id"]).is_dir()]
            self.assertEqual(Counter(m["kind"] for m in members), {None: 6, "association": 3, "hierarchy": 3})
            by_side[side] = {m["pair"] for m in members}
            for row in members:
                self.check_packet(self.root / side / row["id"], row)
        self.assertEqual(len(by_side["A"]), 12)
        self.assertEqual(by_side["A"], by_side["B"])
        answers = packets.read(self.root / "private/automatic.json")
        report = packets.grade(self.root, pin, answers, screen=VISUAL)
        self.assertEqual(report["report"], packets.read(self.root / "private/baseline.json"))
        self.assertEqual(report["mode"], "withheld")

    def check_packet(self, folder, row):
        question = packets.read(folder / "question.json")
        self.assertEqual(question.pop("sha256"), row["sha256"])
        self.assertEqual(digest(question), row["sha256"])
        self.assertEqual(question["image_sha256"], digest_bytes((folder / "map.png").read_bytes()))
        request = question["request"]
        self.assertEqual(set(request), {"instructions", "input", "schema"})
        self.assertEqual(set(request["input"]), {"task"})
        choices = request["schema"]["properties"]
        self.assertCountEqual(choices["kind"]["enum"], [None, "association", "hierarchy"])
        self.assertCountEqual(choices["feature"]["enum"], [None, "route", *row["names"]])
        for secret in ("label_centers_percent", row["pair"], row["id"]):
            self.assertNotIn(secret, json.dumps(request))

    def test_practice_replay_is_separate_and_preserves_invalid_replies(self):
        pin, _ = packets.build(self.root, practice=True, screen=VISUAL)
        self.assertEqual((self.root / "index.html").read_text().count("<section>"), 2)
        with self.assertRaisesRegex(ValueError, "protocol"):
            packets.reproduce(self.root, pin)
        dest = self.root.parent / "one-side"
        packets.export(self.root, pin, "B", dest, screen=VISUAL)
        self.assertEqual(len(list(dest.iterdir())), 2)
        self.assertEqual({p.name for p in dest.glob("*/*")}, {"question.json", "map.png"})
        questions = sorted(dest.glob("*/question.json"))
        self.assertEqual(len(questions), 2)
        packet = packets.read(questions[0])
        request = packet["request"]
        decision = dict(verdict="concern", kind="hierarchy", feature="route")
        reply = dict(decision, observation="Faint stroke.", uncertainty="Display scale.")
        self.assertEqual(decode(reply, request), decision)
        invalid = dict.fromkeys(decision)
        for bad in (dict(reply, observation=" "), dict(reply, extra=True), None, dict(reply, feature="Unknown")):
            self.assertEqual(decode(bad, request), invalid)
        answer = dict(invalid, id=packet["id"], sha256=packet["sha256"])
        report = packets.grade(self.root, pin, [answer], screen=VISUAL)["report"]
        self.assertFalse(report["screen"]["criteria_met"])
        self.assertEqual(report["controls"]["invalid"] + report["faults"]["invalid"], 1)
        for module in (VISUAL.scorer, *VISUAL.protocol_dependencies):
            with (
                self.subTest(module=module.__name__),
                patch.object(module, "__file__", __file__),
                self.assertRaisesRegex(ValueError, "Scorer"),
            ):
                packets.grade(self.root, pin, [], screen=VISUAL)
        images = sorted(self.root.glob("A/*/map.png"))
        self.assertEqual(len(images), 2)
        images[0].write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Set changed"):
            packets.grade(self.root, pin, [], screen=VISUAL)
