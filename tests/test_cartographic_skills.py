"""Exercise offline discovery, exact files, invalid inputs and the design walkthrough."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from unittest import TestCase, skipIf
from unittest.mock import patch
from zipfile import ZipFile

from chart_chandler import cli, skills
from chart_chandler.contracts import ROOT
from chart_chandler.workspace import INSTALLED
from scripts.check_distributions import check_skill_archive, check_skill_catalog


class Skills(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.root)))

    def command(self, *args, code=0):
        out, err = StringIO(), StringIO()
        with patch("sys.argv", ["chart-chandler", *map(str, args)]), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.main(), code, err.getvalue())
        if code == 2:
            self.assertFalse(out.getvalue())
            return err.getvalue()
        return json.loads(out.getvalue())

    def test_cli_discovery_and_one_skill_at_a_time(self):
        expected = {"cartographic-" + suffix for suffix in
                    ("design", "typography", "terrain", "color", "critique", "preference")}
        with patch.object(cli, "Factory", side_effect=AssertionError("No registry on discovery")):
            guides = self.command("skills")
            self.assertEqual(len(guides), len(expected))
            self.assertEqual({g["name"] for g in guides}, expected)
            for entry in guides:
                self.assertEqual(set(entry), {"name", "description", "version", "sha256"})
                name = entry["name"]
                source = ROOT / ".agents/skills" / name
                raw = (source / "SKILL.md").read_bytes()
                self.assertEqual(entry["sha256"], sha256(raw).hexdigest())
                self.assertEqual(self.command("skills", name), dict(entry, markdown=raw.decode("utf-8")))
            for invalid in ("cartographic", "cartographic-missing", "../README.md", "/tmp", ""):
                self.assertIn("Unknown cartography skill", self.command("skills", invalid, code=2))
        self.assertEqual(list(self.root.iterdir()), [])

    @skipIf(INSTALLED, "Client metadata belongs to the source checkout")
    def test_all_checkout_guides_have_matching_client_metadata(self):
        folder = ROOT / ".agents/skills"
        names = {guide["name"] for guide in skills.catalog()}
        self.assertEqual({path.parent.name for path in folder.glob("cartographic-*/SKILL.md")}, names)
        for name in names:
            with self.subTest(name=name):
                # The two interface fields use JSON-quoted strings in this YAML subset.
                interface = (folder / name / "agents/openai.yaml").read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(interface), 3)
                self.assertEqual(interface[0], "interface:")
                self.assertEqual(interface[1], '  display_name: "' + name.replace("-", " ").title() + '"')
                self.assertTrue(interface[2].startswith('  short_description: "'))
                self.assertTrue(json.loads(interface[2].removeprefix("  short_description: ")).strip())

    def test_unlisted_malformed_or_linked_skills_are_never_served(self):
        folder = self.root / ".agents/skills"
        name = "cartographic-critique"
        file = folder / name / "SKILL.md"
        file.parent.mkdir(parents=True)
        manifest = folder / "catalog.json"
        manifest.write_text(json.dumps([name]))
        raw = (ROOT / ".agents/skills" / name / "SKILL.md").read_bytes()
        (folder / "other").mkdir()
        (folder / "other/SKILL.md").write_bytes(raw)
        with patch.object(skills, "ROOT", self.root):
            file.write_bytes(raw.replace(b"\n", b"\r\n"))
            self.assertEqual(len(skills.catalog()), 1)
            self.assertEqual(skills.catalog(name)["sha256"], sha256(file.read_bytes()).hexdigest())
            for broken in (raw.replace(name.encode(), b"cartographic-color"), b"---\n", raw.split(b"\n---\n")[0] + b"\n---\n"):
                file.write_bytes(broken)
                self.assertIn("Invalid skill file", self.command("skills", code=2))
            file.rename(folder / "previous")
            file.symlink_to(folder / "other/SKILL.md")
            self.assertIn("symbolic links", self.command("skills", name, code=2))
            manifest.write_text(json.dumps([name, name]))
            self.assertIn("Repeated skill", self.command("skills", code=2))
            manifest.write_text(json.dumps(["../outside"]))
            self.assertIn("Invalid skill name", self.command("skills", code=2))

    def test_distribution_paths_and_bytes(self):
        prefix = "chart_chandler/resources/"
        paths = [".agents/skills/catalog.json"] + [
            f".agents/skills/{guide['name']}/SKILL.md" for guide in skills.catalog()
        ]
        buffer = BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as source:
            for path in paths:
                source.add(ROOT / path, arcname="chart_chandler-test/" + prefix + path)
        buffer.seek(0)
        with tarfile.open(fileobj=buffer) as source:
            check_skill_archive(source, "services/factory")
            with self.assertRaisesRegex(RuntimeError, "Unexpected skill paths"):
                check_skill_archive(source, "adapters/qgis")

        good = {prefix + path: (ROOT / path).read_bytes() for path in paths}
        first = prefix + paths[1]
        missing = {path: data for path, data in good.items() if path != first}
        cases = [
            (good, None),
            (missing, "Unexpected skill paths"),
            ({**missing, paths[1]: good[first]}, "Unexpected skill paths"),
            ({**good, first: b"altered"}, "Changed skill contents"),
            ({**good, prefix + ".agents/skills/private/SKILL.md": b"extra"}, "Unexpected skill paths"),
        ]
        for entries, error in cases:
            with ZipFile(BytesIO(), "w") as wheel:
                for path, data in entries.items():
                    wheel.writestr(path, data)
                if error:
                    with self.assertRaisesRegex(RuntimeError, error):
                        check_skill_archive(wheel, "services/factory")
                else:
                    check_skill_archive(wheel, "services/factory")

    def test_distribution_catalog_must_include_all_guides(self):
        check_skill_catalog()
        with patch.object(skills, "catalog", return_value=skills.catalog()[:-1]):
            with self.assertRaisesRegex(RuntimeError, "Installed skill catalog"):
                check_skill_catalog()
        with patch.object(skills, "catalog", side_effect=[skills.catalog(), {"markdown": ""}]):
            with self.assertRaisesRegex(RuntimeError, "Empty installed guide"):
                check_skill_catalog()

    def test_read_only_design_example_and_hard_constraint(self):
        request = self.command("propose", ROOT / "examples/agents/crossings.json")
        self.assertEqual(request["status"], "proposed")
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(request))
        options = self.root / "options"
        self.command("agent-design", "--explore", plan, "--output", options)
        offer = json.loads((options / "designs.json").read_bytes())
        self.assertEqual({item["treatment"]["edition"] for item in offer["options"]},
                         {"classic", "field", "transit"})
        for item in offer["options"]:
            self.assertEqual(item["spec"]["status"], "draft")
            proposal = item["spec"]["reviewed_proposal"]
            self.assertEqual((proposal["page_count"], proposal["scale"]), (2, 30000))
        self.assertTrue((options / "comparison.pdf").read_bytes().startswith(b"%PDF"))
        conflict = self.command("propose", ROOT / "examples/intake/conflict.json", code=1)
        self.assertNotEqual(conflict["status"], "proposed")
        self.assertEqual(set(self.root.iterdir()), {options, plan})
