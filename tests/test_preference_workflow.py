"""Exercise the local operator entry points without a reader, work registry or model."""
from base64 import b64decode
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from chart_chandler.contracts import digest, digest_bytes, save
from scripts import preference, study_io


def _arm(i, width=10):
    data = BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text("source", "secret job")
    Image.new("RGB", (width, 8), (i, 80, 60)).save(data, format="PNG", pnginfo=info)
    return dict(candidate=digest(i), pages=[data.getvalue(), data.getvalue()],
                views=[dict(top=0.15, description=f"Stop {i} on sheet {s}") for s in (1, 2)],
                metrics=dict(labels=2, stream_hits=0, road_hits=i, water_hits=0, leaders=1,
                             leader_total_pt=2.75, stream_crossings=0, road_crossings=0))


def _pairs(n):
    return [dict(task="Trace </script> & read", audience="Walkers",
                 baseline=_arm(2*i), alternative=_arm(2*i+1)) for i in range(n)]


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "trial"
        self.reader = self.folder / "reader/Reader.html"
        self.key = self.folder / "private/key.json"
        self.export = self.root / "responses.json"

    @staticmethod
    def cli(*args):
        out = StringIO()
        with redirect_stdout(out):
            preference.main(list(map(str, args)))
        return json.loads(out.getvalue())

    def create(self, n=5):
        with patch.object(preference.preference_proofs, "pairs", return_value=_pairs(n)):
            return self.cli("prepare", self.root, "--mode", "design", "--output", self.folder)

    def test_separation_and_balanced_display(self):
        receipt = self.create()
        self.assertEqual(receipt, self.cli("verify", self.folder, "--sha256", receipt["sha256"]))
        self.assertEqual(list(self.reader.parent.iterdir()), [self.reader])
        key = json.loads(self.key.read_text())
        page = self.reader.read_text()
        self.assertNotIn("Trace </script>", page)
        packet = json.loads(page.split('<script id="packet" type="application/json">')[1].split("</script>")[0])
        self.assertEqual(set(packet), {"version", "study", "pairs"})
        self.assertEqual(receipt["study"], packet["study"])
        sides = [p["challenger"] for p in key["pairs"]]
        self.assertEqual(abs(sides.count("left") - sides.count("right")), 1)
        for row, private in zip(packet["pairs"], key["pairs"], strict=True):
            self.assertEqual(set(row), {"id", "task", "audience", "left", "right", "views"})
            self.assertEqual(row["id"], private["id"])
            self.assertEqual(row["task"], private["task"])
            for side in ("left", "right"):
                arm = private["alternative" if side == private["challenger"] else "baseline"]
                self.assertNotIn(arm["candidate"], page)
                self.assertEqual(row["views"][side], _arm(arm["metrics"]["road_hits"])["views"])
                sheets = [b64decode(s) for s in row[side]]
                self.assertEqual(list(map(digest_bytes, sheets)), arm["pages"])
                with Image.open(BytesIO(sheets[0])) as image:
                    self.assertFalse(image.info)
                    self.assertEqual(image.getpixel((0, 0))[0], arm["metrics"]["road_hits"])

    def test_score_blind_until_complete(self):
        pin = self.create(2)["sha256"]
        key = json.loads(self.key.read_text())
        rows = [dict(id=p["id"], choice=None, pages=[], active_ms=0, note="") for p in key["pairs"]]
        for i, (pair, response) in enumerate(zip(key["pairs"], rows, strict=True)):
            response.update(choice=pair["challenger"], pages=[1, 2], note="Private comment")
            save(self.export, dict(version=key["version"], study=key["study"], responses=rows))
            report = self.cli("score", self.folder, self.export, "--sha256", pin)
            self.assertEqual(report["answered"], i+1)
            if i == 0:
                self.assertNotIn("pairs", report)
                self.assertNotIn("Private comment", str(report))
        self.assertEqual(report["counts"]["alternative"], 2)
        self.assertTrue(report["advisory_only"])

    def test_packet_mutation_and_overwrite(self):
        pin = self.create()["sha256"]
        with self.assertRaises(FileExistsError):
            self.create()
        for path in (self.reader, self.key):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "receipt"):
                preference.inspect_packet(self.folder, pin, self.export)
            path.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "receipt"):
            preference.inspect_packet(self.folder, "0"*64)
        with self.assertRaises(ValueError):
            preference.inspect_packet(self.folder, pin, self.folder)
        for raw in (b'{"x":0,"x":1}', b"NaN", b"\xff", b"x"*1_000_001):
            self.export.write_bytes(raw)
            with self.assertRaises(ValueError):
                preference.inspect_packet(self.folder, pin, self.export)

    def test_misbound_reader_even_with_a_fresh_pin(self):
        self.create()
        key = json.loads(self.key.read_text())
        page = self.reader.read_text()
        packet = json.loads(page.split('<script id="packet" type="application/json">')[1].split("</script>")[0])
        first = packet["pairs"][0]
        original = first["views"]["left"][0]["description"]
        first["views"]["left"][0]["description"] = "Unbound description"
        with self.assertRaisesRegex(ValueError, "contents"):
            preference._audit(key, preference.preference_reader.html(packet).encode())
        first["views"]["left"][0]["description"] = original
        first["left"] = first["right"]
        self.reader.write_text(preference.preference_reader.html(packet))
        pin = preference._pin(self.key.read_bytes(), self.reader.read_bytes())
        for export in (None, self.export):
            with self.assertRaisesRegex(ValueError, "contents"):
                preference.inspect_packet(self.folder, pin, export)
        for bad in (None, 12, dict(left=[1])):
            packet["pairs"][0] = bad
            with self.assertRaises(ValueError):
                preference._audit(key, preference.preference_reader.html(packet).encode())
        for bad_html in (b"", preference.preference_reader.html([]).encode()):
            with self.assertRaises(ValueError):
                preference._audit(key, bad_html)

    def test_bad_inputs_never_publish(self):
        values = _pairs(2)
        values[0]["baseline"]["metrics"]["labels"] += 1
        with self.assertRaisesRegex(ValueError, "label counts"):
            preference._deck(values.copy(), "design")
        values[0]["baseline"] = _arm(10, 12)
        with self.assertRaisesRegex(ValueError, "dimensions"):
            preference._deck(values, "design")
        transparent = BytesIO()
        Image.new("RGBA", (2, 2)).save(transparent, format="PNG")
        with self.assertRaisesRegex(ValueError, "opaque"):
            study_io.normalized_sheet(transparent.getvalue())
        with patch.object(preference.secrets, "token_hex", return_value="0"*24), self.assertRaises(ValueError):
            self.create()
        with patch.object(preference, "_HTML_LIMIT", 100), self.assertRaises(ValueError):
            self.create()
        self.assertFalse(self.folder.exists())
