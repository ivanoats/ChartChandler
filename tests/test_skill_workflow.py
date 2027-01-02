"""Exercise the operator protocol on throwaway materials. No real selections or votes."""
from base64 import b64decode
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from PIL import Image

from chart_chandler import skills
from chart_chandler.hashing import digest_bytes
from scripts import skill_study as study

ROOT = Path(__file__).resolve().parents[1]


def image(scene, style):
    buf = BytesIO()
    Image.new("RGB", (480, 304), (50, len(scene["id"]), 150 + style)).save(buf, format="PNG")
    return buf.getvalue()


def cli(*args):
    out = StringIO()
    with redirect_stdout(out):
        study.main(list(map(str, args)))
    return json.loads(out.getvalue())


class SkillWorkflow(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.plan = self.root / "plan"
        self.study = self.root / "study"
        self.enterContext(patch.object(study.skill_maps, "render", side_effect=image))

    def rehearsal(self):
        receipt = cli("plan", self.plan)
        result = cli("prepare", self.plan, "--sha256", receipt["sha256"], "--output", self.study)
        self.assertEqual(result["kind"], "rehearsal")
        return result["sha256"], json.loads((self.study / "private.json").read_bytes())

    def test_blind_and_counterbalanced(self):
        pin, record = self.rehearsal()
        self.assertEqual([g["name"] for g in record["guides"]], list(study.GUIDES))
        queue = cli("verify", self.study, "--sha256", pin)["queue"]
        self.assertEqual(queue, [r["study"] for r in record["key"]["readers"]])
        assignments = set()
        for reader in record["key"]["readers"]:
            folder = self.study / "readers" / reader["study"]
            self.assertEqual([p.name for p in folder.iterdir()], ["Reader.html"])
            html = (folder / "Reader.html").read_text()
            payload = html.split('<script id="packet" type="application/json">')[1].split("</script>")[0]
            self.assertEqual(digest_bytes(payload.encode()), reader["packet_sha256"])
            packet = json.loads(payload)
            self.assertEqual(set(packet), {"version", "study", "mode", "trials"})
            for field in ("study", "mode"):
                self.assertEqual(packet[field], reader[field])
            for i, (card, trial) in enumerate(zip(packet["trials"], reader["trials"], strict=True)):
                self.assertEqual(set(card), {"id", "choices", "task", "images"})
                for field in ("id", "choices", "task"):
                    self.assertEqual(card[field], trial[field])
                hashes = record["chosen"][trial["case"]]
                arm = trial["guided"]
                assignments.add((reader["mode"], trial["case"], i, arm))
                if reader["mode"] == "reading":
                    expected = [hashes["guided" if arm else "control"]]
                else:
                    expected = [hashes["guided"], hashes["control"]]
                    if arm == "right":
                        expected.reverse()
                self.assertEqual([digest_bytes(b64decode(src)) for src in card["images"]], expected)
        self.assertEqual(len(assignments), 64)

    def test_recorded_selection_and_aggregate(self):
        settings = "b"*64
        receipt = cli("plan", self.plan, "--selector", "example-v1", "--settings-sha256", settings,
                      "--guide", "cartographic-color")
        plan = json.loads((self.plan / "private.json").read_bytes())
        queue = cli("verify-plan", self.plan, "--sha256", receipt["sha256"])["queue"]
        self.assertEqual([item["folder"] for item in queue], plan["queue"])
        self.assertEqual(len({item["request"] for item in queue}), 8)
        rows = []
        for kits in plan["kits"].values():
            briefs = {}
            for role, kit in kits.items():
                folder = self.plan / "selectors" / kit["folder"]
                raw = (folder / "brief.json").read_bytes()
                self.assertEqual(digest_bytes(raw), kit["request"])
                brief = json.loads(raw)
                self.assertNotIn("answer", brief)
                self.assertEqual(brief.pop("guides"), [skills.catalog("cartographic-color")] if role == "guided" else [])
                for filename, sha in brief["images"].items():
                    self.assertEqual(digest_bytes((folder / filename).read_bytes()), sha)
                briefs[role] = brief
                rows.append(dict(session=kit["folder"], request=kit["request"], choice="B",
                                 selector="example-v1", settings_sha256=settings))
            self.assertEqual(briefs["guided"], briefs["control"])
        for change in (dict(selector="other"), dict(settings_sha256="x"), dict(choice="D"), dict(choice=[]),
                       dict(session=rows[1]["session"]), dict(request=rows[1]["request"]), dict(request="old")):
            self.assertRaises(ValueError, study._picks, plan, [dict(rows[0], **change), *rows[1:]])
        self.assertRaises(ValueError, study._picks, plan, rows[:-1])
        self.assertRaises(ValueError, study._picks, dict(plan, kind="rehearsal"), rows)
        file = self.root / "log.json"
        file.write_text(json.dumps(rows))
        result = cli("prepare", self.plan, "--sha256", receipt["sha256"], "--output", self.study, "--selections", file)
        self.assertEqual(result["kind"], "recorded")
        paths = []
        for reader in json.loads((self.study / "private.json").read_bytes())["key"]["readers"]:
            path = self.root / (reader["study"] + ".json")
            path.write_text(json.dumps(dict(version=study.VERSION, study=reader["study"],
                                            packet_sha256=reader["packet_sha256"],
                                            answers=[dict(id=t["id"], choice="unsure", ms=50)
                                                     for t in reader["trials"]])))
            paths.append(path)
        args = ("score", self.study, "--sha256", result["sha256"])
        partial = cli(*args, *paths[:-1])
        self.assertEqual(partial["answered"], 60)
        for field in ("reading", "preference", "chosen", "guides"):
            self.assertNotIn(field, partial)
        final = cli(*args, *paths)
        self.assertEqual(final, cli(*args, *reversed(paths)))
        self.assertEqual(final["reading"]["overall"]["control"]["unsure"], 16)
        self.assertEqual(final["preference"]["overall"]["identical_pairs"]["unsure"], 32)
        self.assertEqual(final["plan_sha256"], receipt["sha256"])

    def test_tamper_and_boundaries(self):
        self.assertRaises(ValueError, study.plan, self.plan, ["cartographic-preference"])
        self.assertRaises(ValueError, study.plan, self.plan, study.GUIDES, "model")
        pin, record = self.rehearsal()
        self.assertRaises(FileExistsError, study.plan, self.plan, study.GUIDES)
        self.assertRaises(ValueError, study.inspect_study, self.study, "a"*64)
        self.assertRaises(ValueError, study._open, self.study, pin, "plan")
        for extra in ("notes", "readers/unlisted"):
            folder = self.study / extra
            folder.mkdir()
            self.assertRaises(ValueError, study.inspect_study, self.study, pin)
            folder.rmdir()
        path = self.study / "readers" / record["key"]["readers"][0]["study"] / "Reader.html"
        path.write_bytes(b"changed")
        self.assertRaises(ValueError, study.inspect_study, self.study, pin, [])
        path.rename(self.root / "elsewhere")
        path.symlink_to(self.root / "elsewhere")
        self.assertRaises(ValueError, study.inspect_study, self.study, pin)
        plan_pin = digest_bytes((self.plan / "private.json").read_bytes())
        folder = self.plan / "selectors" / cli("verify-plan", self.plan, "--sha256", plan_pin)["queue"][0]["folder"]
        (folder / "notes.txt").write_text("leak")
        self.assertRaises(ValueError, study.prepare, self.plan, plan_pin, self.root / "new")
        with patch.object(study.skill_reader, "render", return_value=b"invalid"):
            self.assertRaises(ValueError, study._document, {})
        with patch.object(study.skill_maps, "render", return_value=image({"id": "copy"}, 0)):
            self.assertRaises(ValueError, study._images, {})

    @skipUnless(os.getenv("CHART_BROWSER_TESTS") or os.getenv("CHART_CHANDLER_NATIVE"),
                "Set CHART_BROWSER_TESTS=1 with Chromium installed")
    def test_offline_reader(self):
        _, record = self.rehearsal()
        pages = {r["mode"]: self.study / "readers" / r["study"] / "Reader.html" for r in record["key"]["readers"]}
        subprocess.run(["node", "tests/renderers/web/skill-reader.mjs", pages["reading"], pages["preference"]],
                       check=True, cwd=ROOT, timeout=60)
