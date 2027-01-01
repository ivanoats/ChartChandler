"""Assignment boundaries, offline reproduction and answer binding for Phase 7."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
import sys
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

    def test_reproducible_counterbalancing_with_fresh_assignments(self):
        splits = set()
        for nonce in range(20):
            secret = digest(["test", nonce])
            slots = list(screen.schedule(secret, False))
            self.assertEqual(slots, list(screen.schedule(secret, False)))
            self.assertEqual(len({seed for seed, _, _ in slots}), 12)
            counts = Counter((kind, side) for _, kind, side in slots)
            self.assertEqual(counts, {(kind, side): 2 for kind in screen.KINDS for side in ("A", "B")})
            splits.add(tuple(side for _, _, side in slots))
        self.assertGreater(len(splits), 1)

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
        images = sorted(root.glob("A/*/map.png"))
        prompts = sorted(root.glob("B/*/question.json"))
        self.assertEqual((len(images), len(prompts)), (3, 3))
        for path in (images[0], prompts[0], root / "private/key.json"):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                screen.grade(root, pin, [])
            path.write_bytes(original)
        with self.assertRaises(ValueError):
            screen.grade(root, pin, screen.read(self.root / "private/automatic.json"))

    def test_single_list_export_has_no_twins_or_private_files(self):
        root = self.root
        self.assertNotIn("seed", screen.read(root / "manifest.json"))
        destination = root.parent / "export"
        screen.export(root, self.pin, "B", destination)
        expected = {p.relative_to(root / "B") for p in (root / "B").rglob("*") if p.is_file()}
        actual = {p.relative_to(destination) for p in destination.rglob("*") if p.is_file()}
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), 24)
        ids = {p.parent.name for p in actual}
        self.assertTrue(ids.isdisjoint(p.name for p in (root / "A").iterdir()))
        for item in actual:
            self.assertIn(item.name, {"question.json", "map.png"})
            self.assertEqual((root / "B" / item).read_bytes(), (destination / item).read_bytes())
        for side, path in (("B", root / "out"), ("private", root.parent / "refused")):
            with self.assertRaises(ValueError):
                screen.export(root, self.pin, side, path)

    def test_failed_build_cannot_publish_a_partial_set(self):
        root = self.root.parent / "interrupted"
        with (
            patch.object(screen, "_automatic", side_effect=ValueError("interrupted")),
            self.assertRaisesRegex(ValueError, "interrupted"),
        ):
            screen.build(root, practice=True)
        self.assertFalse(root.exists())

    def test_reject_changed_membership_tools_or_rebuilt_content(self):
        root = self.root.parent / "moved"
        pin, _ = screen.build(root, practice=True)
        folder = sorted((root / "A").iterdir())[0]
        moved = root / "B" / folder.name
        folder.rename(moved)
        with self.assertRaisesRegex(ValueError, "Set changed"):
            screen.reproduce(root, pin)
        moved.rename(folder)
        with (
            patch.object(screen, "_versions", return_value={}),
            self.assertRaisesRegex(ValueError, "Toolchain"),
        ):
            screen.reproduce(root, pin)
        with (
            patch.object(screen, "TASK", "Drift"),
            self.assertRaisesRegex(ValueError, "Replay differs"),
        ):
            screen.reproduce(root, pin)

    def test_cli_binds_both_json_and_exact_file(self):
        root = self.root.parent / "binding"
        pin, _ = screen.build(root, practice=True)
        answers = self.root.parent / "answers.json"
        answers.write_bytes(b"[ ]\n")
        argv = ["critic_holdout", "score", str(root), "--pin", pin, str(answers)]
        with patch.object(sys, "argv", argv), redirect_stdout(StringIO()) as output:
            screen.main()
        result = json.loads(output.getvalue())
        self.assertEqual(result["file_sha256"], digest_bytes(answers.read_bytes()))
        self.assertEqual(result["answers_sha256"], digest([]))

    def test_reject_duplicate_json_fields(self):
        answers = self.root.parent / "bad.json"
        answers.write_text('[{"verdict":"abstain","verdict":"clear"}]')
        with self.assertRaises(ValueError):
            screen.read(answers)
