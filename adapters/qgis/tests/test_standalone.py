# SPDX-License-Identifier: GPL-3.0-only
"""Run from the unpacked adapter with no factory, application data or import path."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
EXECUTABLE = HERE.parent / "chart-render"
TYPEFACES = {} if sys.platform == "darwin" else {"typefaces": "liberation-2.1.5"}
sys.path.insert(0, str(HERE.parent))
import qgis_renderer as launcher  # noqa: E402


class Standalone(unittest.TestCase):
    def command(self, *args):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run([EXECUTABLE, *args], cwd=folder, capture_output=True,
                                  env={"PATH": "/usr/bin:/bin", "HOME": folder}, timeout=10)

    def test_capabilities_without_runtime(self):
        result = self.command("--capabilities")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(protocol="map-batch-1",
                                                          operations=["sheet", "plates", "study"], **TYPEFACES))

    def test_no_arbitrary_path(self):
        self.assertNotEqual(self.command("../job.json").returncode, 0)

    def test_changed_resource_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            font = Path(folder) / "Face.ttf"
            font.write_bytes(b"substitute")
            with self.assertRaisesRegex(ValueError, "Face.ttf changed"):
                launcher._check_resources({font: launcher.LINUX_FACES["LiberationSans-Bold"]})
            with self.assertRaises(FileNotFoundError):
                launcher._check_resources({font.with_name("absent.ttf"): "0" * 64})

    def test_linux_runtime_is_isolated_and_pins_every_face(self):
        profile = Path("/job/.renderer-home")
        with patch.object(Path, "is_file", return_value=True):
            python, pinned, env = launcher._linux(profile)
        self.assertEqual(python, Path("/usr/bin/python3"))
        self.assertEqual({Path(p).name for p in pinned},
                         {"proj.db", *(name + ".ttf" for name in launcher.LINUX_FACES)})
        self.assertEqual(env["FONTCONFIG_FILE"], "/job/.renderer-home/fonts.conf")
        self.assertEqual(launcher.FONT_CONFIG.count("<dir"), 1)
        self.assertNotIn("<include", launcher.FONT_CONFIG)
        with patch.object(Path, "is_file", return_value=False), self.assertRaisesRegex(FileNotFoundError, "container"):
            launcher._linux(profile)

    @unittest.skipUnless(os.getenv("CHART_CHANDLER_NATIVE") == "1", "opt in to native rendering")
    def test_native_sheet(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "fixture"
            shutil.copytree(HERE / "fixture", work)
            result = subprocess.run([EXECUTABLE, "job.json"], cwd=work, capture_output=True,
                                    env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin"}, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            report = json.loads((work / "result.json").read_bytes())
            self.assertEqual(report["protocol"], "map-batch-1")
            self.assertEqual(report["operation"], "sheet")
            self.assertEqual(report["versions"]["qgis"], "4.4.1-Auckland")
            self.assertEqual(report["versions"].get("typefaces"), TYPEFACES.get("typefaces"))
            self.assertEqual(report["files"], ["map.gpkg", "map.pdf", "map.png", "map.qgz"])
            files = work / "artifacts"
            with ZipFile(files / "map.qgz") as archive:
                xml = archive.read("map.qgs")
                self.assertIn(b"./map.gpkg|layername=route", xml)
                self.assertNotIn(str(work).encode(), xml)
            self.assertTrue((files / "map.pdf").read_bytes().startswith(b"%PDF"))
            self.assertTrue((files / "map.png").read_bytes().startswith(b"\x89PNG"))
