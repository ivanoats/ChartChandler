# SPDX-License-Identifier: GPL-3.0-only
"""Batch CLI. Replace the launcher process so cancellation reaches native Python."""
import hashlib
import json
import os
from pathlib import Path
import sys

APP_NAME = "QGIS-final-4_4_1.app"
PROTOCOL = "map-batch-1"
OPERATIONS = ["sheet", "plates", "study"]


def qgis_app():
    for directory in (Path.home() / "Applications", Path("/Applications")):
        bundle = directory / APP_NAME
        if (bundle / "Contents/MacOS/python").is_file():
            return bundle.resolve()
    raise FileNotFoundError(f"Install {APP_NAME} in ~/Applications or /Applications")


def _check_resources(app):
    # Identify the bundled CRS database and system typefaces without copying
    # font files into the project. Rebaseline deliberately after OS updates.
    pinned = {
        app / "Contents/Resources/qgis/proj/proj.db":
            "509dc29c74286dcb800978add6ff46419e7761de18d1ffe1a123b0aac7963131",
        Path("/System/Library/Fonts/Avenir Next.ttc"):
            "e03834eefdb4164c2af2c35b985285eb4fd67ff8db54aaed3bdc6d9c8b7f3c3c",
        Path("/System/Library/Fonts/Supplemental/Georgia.ttf"):
            "4f54eb299fccea7f103edeb0d92437359bfd4441811d53222b82b335369f6218",
    }
    for path, expected in pinned.items():
        with path.open("rb") as handle:
            if hashlib.sha256(handle.read()).hexdigest() != expected:
                raise ValueError(f"{path.name} changed. Recheck S4 before rendering.")


def main():
    if sys.argv[1:] == ["--capabilities"]:
        print(json.dumps({"protocol": PROTOCOL, "operations": OPERATIONS}))
        return
    if sys.argv[1:] != ["job.json"]:
        raise SystemExit("Usage: chart-render --capabilities | chart-render job.json")
    job = json.loads(Path("job.json").read_bytes())
    if job.get("protocol") != PROTOCOL or job.get("operation") not in OPERATIONS:
        raise ValueError("Unsupported map batch job")
    app = qgis_app()
    _check_resources(app)
    profile = Path.cwd() / ".renderer-home"
    profile.mkdir(mode=0o700)
    data = app / "Contents/Resources/qgis"
    env = dict(PATH="/usr/bin:/bin", HOME=str(profile), CFFIXED_USER_HOME=str(profile),
               QGIS_CUSTOM_CONFIG_PATH=str(profile), QGIS_PREFIX_PATH=str(app),
               QT_QPA_PLATFORM="offscreen", PYTHONNOUSERSITE="1", OPENBLAS_NUM_THREADS="1",
               MPLCONFIGDIR=str(profile), PROJ_NETWORK="OFF", PROJ_DATA=str(data / "proj"),
               GDAL_DATA=str(data / "gdal"))
    python = app / "Contents/MacOS/python"
    os.execve(python, [python, "-B", "-P", Path(__file__).with_name("worker.py")], env)
