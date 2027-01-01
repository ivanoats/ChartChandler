"""Assignment boundaries, offline reproduction and answer binding for Phase 7."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import digest, digest_bytes
from scripts import critic_holdout as screen


class HoldoutPackets(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = TemporaryDirectory()
        cls.addClassCleanup(cls.workspace.cleanup)
        cls.root = Path(cls.workspace.name) / "sample"
        # Throwaway test seed only. Never load the actual held-out folder in CI.
        with patch.object(screen, "token_hex", return_value="b" * 64):
            cls.pin, cls.baseline = screen.build(cls.root)
        cls.key = screen.read(cls.root / "private/key.json")

    def test_opposite_sessions_are_balanced_and_do_not_reveal_assignments(self):
        self.assertFalse((self.root / "index.html").exists())
        pairs = []
        for side in ("A", "B"):
            rows = [row for row in self.key if (self.root / side / row["id"]).is_dir()]
            self.assertEqual(Counter(row["kind"] for row in rows), {None: 6, "water": 2, "road": 2, "stream": 2})
            pairs.append({row["pair"] for row in rows})
            self.assertEqual(len(pairs[-1]), 12)
        self.assertEqual(pairs[0], pairs[1])
        self.assertEqual(len({s[0] for s in screen.schedule(screen.PRACTICE, True)}), 3)

    def test_packet_contains_only_the_map_and_grounded_task(self):
        for folder in self.root.glob("[AB]/*"):
            self.assertEqual({p.name for p in folder.iterdir()}, {"map.png", "question.json"})
            question = screen.read(folder / "question.json")
            self.assertEqual(set(question), {"id", "sha256", "image_sha256", "request"})
            self.assertEqual(question["id"], folder.name)
            self.assertEqual(question["image_sha256"], digest_bytes((folder / "map.png").read_bytes()))
            self.assertEqual(question.pop("sha256"), digest(question))
            request = question["request"]
            self.assertEqual(set(request), {"task", "sheet", "answer", "label_centers_percent", "coordinates"})
            self.assertEqual(set(request["answer"]), {"verdict", "kind", "feature", "rule"})
            self.assertEqual(request["answer"]["feature"], sorted(request["label_centers_percent"]))
            self.assertEqual(request["task"], screen.TASK)

    def test_score_uses_the_whole_pinned_assignment(self):
        answers = screen.read(self.root / "private/automatic.json")
        self.assertEqual(screen.grade(self.root, self.pin, answers)["report"], self.baseline)
        self.assertEqual(screen.grade(self.root, self.pin, [])["report"]["faults"]["missing"], 12)
        with self.assertRaises(ValueError):
            screen.grade(self.root, "0" * 64, answers)
        with self.assertRaises(FileExistsError):
            screen.build(self.root)

    def test_practice_replays_and_rejects_changes_to_either_side(self):
        root = self.root.parent / "practice"
        pin, report = screen.build(root, practice=True)
        self.assertFalse(report["screen"]["criteria_met"])
        self.assertEqual((root / "index.html").read_text().count("<section>"), 3)
        screen.reproduce(root, pin)
        for path in (next(root.glob("A/*/map.png")), next(root.glob("B/*/question.json")), root / "private/key.json"):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                screen.grade(root, pin, [])
            path.write_bytes(original)
        with self.assertRaises(ValueError):
            screen.grade(root, pin, screen.read(self.root / "private/automatic.json"))

    def test_reject_duplicate_json_fields(self):
        answers = self.root.parent / "bad.json"
        answers.write_text('[{"verdict":"abstain","verdict":"clear"}]')
        with self.assertRaises(ValueError):
            screen.read(answers)
