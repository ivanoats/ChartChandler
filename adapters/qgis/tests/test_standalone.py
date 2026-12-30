# SPDX-License-Identifier: GPL-3.0-only
"""Run from the unpacked adapter with no factory, application data or import path."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
EXECUTABLE = HERE.parent / "chart-render"


class Standalone(unittest.TestCase):
    def command(self, *args):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run([EXECUTABLE, *args], cwd=folder, capture_output=True,
                                  env={"PATH": "/usr/bin:/bin", "HOME": folder}, timeout=10)

    def test_capabilities_without_runtime(self):
        result = self.command("--capabilities")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(protocol="map-batch-1",
                                                          operations=["sheet", "plates", "study"]))

    def test_no_arbitrary_path(self):
        self.assertNotEqual(self.command("../job.json").returncode, 0)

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
            self.assertEqual(report["files"], ["map.gpkg", "map.pdf", "map.png", "map.qgz"])
            files = work / "artifacts"
            with ZipFile(files / "map.qgz") as archive:
                xml = archive.read("map.qgs")
                self.assertIn(b"./map.gpkg|layername=route", xml)
                self.assertNotIn(str(work).encode(), xml)
            self.assertTrue((files / "map.pdf").read_bytes().startswith(b"%PDF"))
            self.assertTrue((files / "map.png").read_bytes().startswith(b"\x89PNG"))
