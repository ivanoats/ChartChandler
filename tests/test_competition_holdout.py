"""Exercise the public visual competition procedure without contacting any provider."""
from collections import Counter
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from chart_chandler.contracts import digest
from scripts import competition_holdout as screen, critic_holdout as packets
from scripts.visual_holdout import VISUAL

PROTOCOL = screen.COMPETITION


class CompetitionPackets(TestCase):
    def test_each_list_balances_the_layer_leg_and_distance(self):
        assignments = set()
        for i in range(12):
            secret = digest(["test", i])
            slots = list(packets.schedule(secret, False, screen=PROTOCOL))
            self.assertEqual(slots, list(screen.plan(secret, False)))
            self.assertEqual(len({s for s, _, _ in slots}), 16)
            assignments.add(tuple(side for _, _, side in slots))
            for kind in ("road", "stream"):
                for side in ("A", "B"):
                    codes = [int(s, 16) % 8 for s, k, group in slots if k == kind and group == side]
                    self.assertCountEqual([n % 4 for n in codes], range(4))
                    self.assertCountEqual([n // 4 for n in codes], [0, 0, 1, 1])
        self.assertGreater(len(assignments), 1)
        with patch.object(PROTOCOL.scorer, "MIN_PAIRS", 6), self.assertRaises(ValueError):
            list(screen.plan(secret, False))

    def test_full_set_has_one_legend_and_matched_prompts(self):
        with TemporaryDirectory() as tmp, patch.object(packets, "token_hex", return_value="d" * 64):
            root = Path(tmp) / "set"
            pin, baseline = packets.build(root, screen=PROTOCOL)
            self.assertFalse((root / "index.html").exists())
            rows = packets.read(root / "private/key.json")
            prompts = {}
            footers = set()
            for side in ("A", "B"):
                members = [r for r in rows if (root / side / r["id"]).is_dir()]
                self.assertEqual(Counter(r["kind"] for r in members), {None: 8, "road": 4, "stream": 4})
                self.assertEqual(len({r["pair"] for r in members}), 16)
                for row in members:
                    folder = root / side / row["id"]
                    footers.add(screen.footer((folder / "map.png").read_bytes()))
                    request = packets.read(folder / "question.json")["request"]
                    self.assertEqual(prompts.setdefault(row["pair"], request), request)
                    self.assertEqual(set(request), {"input", "instructions", "schema"})
                    self.assertEqual(request["input"], {"task": screen.TASK})
                    self.assertNotIn("spacing", request["schema"]["properties"])
                    schema = request["schema"]["properties"]
                    self.assertCountEqual(schema["feature"]["enum"], [None, *row["names"]])
                    self.assertCountEqual(schema["kind"]["enum"], [None, "road", "stream"])
            self.assertEqual(len(footers), 1)
            groups = Counter((r["kind"], r["leg"], r["spacing"]) for r in rows if r["kind"])
            self.assertEqual(groups, {(k, i, s): 1 for k in ("road", "stream")
                                      for i in range(4) for s in ("closer", "wider")})
            answers = packets.read(root / "private/automatic.json")
            self.assertEqual(packets.grade(root, pin, answers, screen=PROTOCOL)["report"], baseline)

    def test_practice_is_separate_and_pinned(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "practice"
            pin, report = packets.build(root, practice=True, screen=PROTOCOL)
            self.assertFalse(report["screen"]["criteria_met"])
            self.assertEqual((root / "index.html").read_text().count("<section>"), 2)
            with self.assertRaisesRegex(ValueError, "protocol"):
                packets.reproduce(root, pin, screen=VISUAL)
            for module in (PROTOCOL.inspector, screen, packets):
                with (
                    self.subTest(module=module.__name__),
                    patch.object(module, "__file__", __file__),
                    self.assertRaisesRegex(ValueError, "Scorer"),
                ):
                    packets.reproduce(root, pin, screen=PROTOCOL)
            dest = root.parent / "one-side"
            packets.export(root, pin, "A", dest, screen=PROTOCOL)
            self.assertCountEqual([p.name for p in dest.glob("*/*")], ["map.png", "question.json"] * 2)

    def test_spacing_must_match_the_printed_page(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mismatch"
            measure = PROTOCOL.inspector.measure

            def swapped(pdf):
                row = measure(pdf)
                return dict(row, spacing="closer" if row["spacing"] == "wider" else "wider")

            with (
                patch.object(PROTOCOL.inspector, "measure", side_effect=swapped),
                self.assertRaisesRegex(ValueError, "spacing"),
            ):
                packets.build(root, practice=True, screen=PROTOCOL)
            self.assertFalse(root.exists())

    def test_set_checks_across_pairs_and_sessions(self):
        def picture(width=1240, color="white"):
            buf = BytesIO()
            image = Image.new("RGB", (width, 898), "white")
            image.putpixel((75, 820), (0, 0, 0) if color == "black" else (255, 255, 255))
            image.save(buf, "PNG")
            return buf.getvalue()

        png = picture()
        cases = [(side, dict(pair=pair, kind=None), dict(request={}), png, b"") for pair in (1, 2)
                 for side in ("A", "B")]
        side, row, packet, _, pdf = cases[-1]
        for change, message in (
            ((side, row, packet, picture(800), pdf), "dimensions"),
            ((side, row, packet, picture(color="black"), pdf), "legend"),
            ((side, row, dict(request={"hint": 1}), png, pdf), "questions"),
            (("A", row, packet, png, pdf), "Split"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                screen.verify_set([*cases[:-1], change], True, PROTOCOL.practice_seed)
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            screen.verify_set(cases, False, "sample")
