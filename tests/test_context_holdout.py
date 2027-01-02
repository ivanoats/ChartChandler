"""Exercise blind assignment, practice isolation and replay without model access."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from chart_chandler.contracts import digest
from scripts import context_holdout as study
from scripts.critic_holdout import read


class ContextPackets(TestCase):
    def test_each_direction_balances_family_and_answer(self):
        for secret, n in ((study.PRACTICE, 1), ("new", 3)):
            groups = list(study.plan(secret))
            self.assertEqual(len(groups), 4*n+4)
            for field in (0, 1):
                counts = Counter((group[field], group[-1]) for group in groups if not group[2])
                self.assertEqual(sorted(counts.values()), [n]*4)
            self.assertEqual(Counter(g[-1] for g in groups if g[2]), {0: 2, 1: 2})

    def test_full_set_has_one_question_and_no_leaking_packet_fields(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "set"
            pin = study.build(root)
            self.assertFalse((root / "index.html").exists())
            key = read(root / "private/key.json")
            self.assertEqual(len(key), 40)
            self.assertEqual(len({r["group"] for r in key}), 16)
            self.assertEqual(Counter(r["target"] for r in key), {"left": 20, "right": 20})
            baseline = read(root / "private/baseline.json")
            self.assertEqual(baseline["controls"]["correct"], 4)
            for group in baseline["by_condition"].values():
                self.assertEqual(group["correct"], 12)
            grouping = read(root / "private/grouping.json")
            self.assertEqual(grouping["by_condition"]["neutral"]["unsure"], 12)
            self.assertEqual(grouping["by_condition"]["opposing"]["wrong"], 12)
            self.assertEqual(grouping["by_condition"]["supporting"]["correct"], 12)
            self.assertEqual(grouping["controls"]["unsure"], 4)
            export = root.parent / "out"
            study.export(root, pin, export)
            self.assertEqual(len(list(export.iterdir())), 40)
            prompt = json.dumps(study.REQUEST).lower()
            for term in ("island", "woodland", "offset", "closer", "target", "supporting", "opposing"):
                self.assertNotIn(term, prompt)
            for row in key:
                folder = export / row["id"]
                self.assertEqual({p.name for p in folder.iterdir()}, {"question.json", "map.png"})
                with Image.open(folder / "map.png") as image:
                    self.assertFalse(image.info)
                packet = read(folder / "question.json")
                self.assertEqual(packet.keys(), {"id", "sha256", "request", "image_sha256"})
                self.assertEqual(packet["request"], study.REQUEST)
                self.assertEqual(packet.pop("sha256"), row["sha256"])
                self.assertEqual(digest(packet), row["sha256"])
                self.assertEqual(packet["image_sha256"], study.digest_bytes((folder / "map.png").read_bytes()))

    def test_practice_replays_and_scores_raw_answers_without_fixing_them(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "practice"
            pin = study.build(root, practice=True)
            self.assertEqual((root / "index.html").read_text().count("<section>"), 4)
            key = read(root / "private/key.json")
            rows = [dict(id=r["id"], sha256=r["sha256"], reply=dict(choice=r["target"], observation="Nearby."))
                    for r in key]
            rows[0]["reply"] = None
            rows[1]["reply"]["choice"] = "unsure"
            rows[2]["reply"]["observation"] = " "
            rows.pop()
            result = study.grade(root, pin, rows)
            self.assertEqual(result["records_sha256"], digest(rows))
            self.assertEqual(result["valid_choice_but_malformed_reply"], [rows[2]["id"]])
            self.assertEqual(result["report"]["mode"], "practice")
            counts = Counter(c["outcome"] for c in result["report"]["cases"])
            self.assertEqual(counts, {"correct": 12, "invalid": 2, "unsure": 1, "missing": 1})
            with self.assertRaises(FileExistsError):
                study.build(root)
            with self.assertRaisesRegex(ValueError, "separate"):
                study.export(root, pin, root / "inside")
            for module in (study.context_ink, study.contracts):
                with patch.object(module, "__file__", __file__), self.assertRaisesRegex(ValueError, "source"):
                    study.packets.check(root, pin, screen=study.Protocol())
            with (patch.object(study, "distribution_version", return_value="changed") as version,
                  self.assertRaisesRegex(ValueError, "Scorer")):
                study.grade(root, pin, rows)
            version.assert_called_once_with("jsonschema")
            (root / "maps" / key[0]["id"] / "map.png").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Set changed"):
                study.grade(root, pin, rows)

    def test_cli_and_failed_rebuild(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "study"
            with patch.object(study, "_cases", return_value=[]), self.assertRaises(ValueError):
                study.build(root)
            self.assertFalse(root.exists())
            with (patch.object(sys, "argv", ["study", "build", str(root), "--practice"]),
                  redirect_stdout(StringIO()) as out):
                study.main()
            pin = out.getvalue().strip()
            args = ["study", "verify", str(root), "--pin", pin]
            with (patch.object(sys, "argv", args), patch.object(study, "_generate", return_value="wrong"),
                  self.assertRaisesRegex(ValueError, "differs")):
                study.main()
