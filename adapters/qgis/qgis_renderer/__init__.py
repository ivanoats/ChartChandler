# SPDX-License-Identifier: GPL-3.0-only
"""Batch CLI. Replace the launcher process so cancellation reaches native Python."""
import hashlib
import json
import os
from pathlib import Path
import sys

from .typefaces import REPORT

APP_NAME = "QGIS-final-4_4_1.app"
PROTOCOL = "map-batch-1"
OPERATIONS = ["sheet", "plates", "study"]

# Identify the CRS database and system typefaces by their bytes. Rebaseline deliberately
# after an OS or image update.
MAC_PROJ = "509dc29c74286dcb800978add6ff46419e7761de18d1ffe1a123b0aac7963131"
MAC_FONTS = {
    "/System/Library/Fonts/Avenir Next.ttc":
        "e03834eefdb4164c2af2c35b985285eb4fd67ff8db54aaed3bdc6d9c8b7f3c3c",
    "/System/Library/Fonts/Supplemental/Georgia.ttf":
        "4f54eb299fccea7f103edeb0d92437359bfd4441811d53222b82b335369f6218",
}
# QGIS 4.4.1 on Debian trixie with the fonts-liberation 1:2.1.5-3 files.
LINUX_PROJ = "8bbb2ea3a88c44383f51e205755c32bff09b8aff7937eca001a1cd519714be60"
LINUX_FONTS = Path("/usr/share/fonts/truetype/liberation")
LINUX_FACES = {
    "LiberationSans-Bold": "3973aa5054fb467dd5627245d3dc82e37bf16fe075756156a570455871351582",
    "LiberationSans-Italic": "830c5fa600505fb4c1a271b4271c53c44bae43f492b2a240d0e98a3a7a380121",
    "LiberationSans-Regular": "4659bc0c58c5028dd488ec928d41d9265db43d9b669fc14ca8b0832daca7b144",
    "LiberationSerif-Bold": "9e66c25e20868756bf12eb24a520a4552727c9cd108f577f7ae33e3c0110e39c",
    "LiberationSerif-Italic": "eaeaf7f2b12544ecde64290c1fa7ec403ff70fd58b313637b265400b20249242",
    "LiberationSerif-Regular": "705903ae1382f0150f115d6f10a30f5b2f3d6ade649c474afe6366c39174fb65",
}


def qgis_app():
    for directory in (Path.home() / "Applications", Path("/Applications")):
        bundle = directory / APP_NAME
        if (bundle / "Contents/MacOS/python").is_file():
            return bundle.resolve()
    raise FileNotFoundError(f"Install {APP_NAME} in ~/Applications or /Applications")


def _check_resources(pinned):
    for path, expected in pinned.items():
        with Path(path).open("rb") as handle:
            if hashlib.sha256(handle.read()).hexdigest() != expected:
                raise ValueError(f"{Path(path).name} changed. Recheck S4 before rendering.")


def _mac(profile):
    app = qgis_app()
    data = app / "Contents/Resources/qgis"
    return app / "Contents/MacOS/python", {data / "proj/proj.db": MAC_PROJ, **MAC_FONTS}, dict(
        CFFIXED_USER_HOME=str(profile), QGIS_PREFIX_PATH=str(app),
        PROJ_DATA=str(data / "proj"), GDAL_DATA=str(data / "gdal"))


def _linux(profile):
    bindings = Path("/usr/share/qgis/python")
    if not (bindings / "qgis/__init__.py").is_file():
        raise FileNotFoundError("QGIS is not installed. Use the print container described in adapters/qgis/README.md")
    pinned = {"/usr/share/proj/proj.db": LINUX_PROJ}
    pinned.update((LINUX_FONTS / f"{name}.ttf", digest) for name, digest in LINUX_FACES.items())
    # The generated font configuration is the only one QGIS sees, so nothing else can be substituted.
    return Path("/usr/bin/python3"), pinned, dict(
        QGIS_PREFIX_PATH="/usr", PYTHONPATH=str(bindings), PROJ_DATA="/usr/share/proj",
        GDAL_DATA="/usr/share/gdal", FONTCONFIG_FILE=str(profile / "fonts.conf"))


# With prefix="xdg" the cache stays in the job's private HOME.
FONT_CONFIG = ('<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n<fontconfig>\n'
               f"  <dir>{LINUX_FONTS}</dir>\n"
               '  <cachedir prefix="xdg">fontconfig</cachedir>\n</fontconfig>\n')


def main():
    if sys.argv[1:] == ["--capabilities"]:
        print(json.dumps({"protocol": PROTOCOL, "operations": OPERATIONS, **REPORT}))
        return
    if sys.argv[1:] != ["job.json"]:
        raise SystemExit("Usage: chart-render --capabilities | chart-render job.json")
    job = json.loads(Path("job.json").read_bytes())
    if job.get("protocol") != PROTOCOL or job.get("operation") not in OPERATIONS:
        raise ValueError("Unsupported map batch job")
    profile = Path.cwd() / ".renderer-home"
    python, pinned, runtime = (_mac if sys.platform == "darwin" else _linux)(profile)
    _check_resources(pinned)
    profile.mkdir(mode=0o700)
    if "FONTCONFIG_FILE" in runtime:
        (profile / "fonts.conf").write_text(FONT_CONFIG)
    env = dict(PATH="/usr/bin:/bin", HOME=str(profile), QGIS_CUSTOM_CONFIG_PATH=str(profile),
               QT_QPA_PLATFORM="offscreen", PYTHONNOUSERSITE="1", OPENBLAS_NUM_THREADS="1",
               MPLCONFIGDIR=str(profile), PROJ_NETWORK="OFF", **runtime)
    os.execve(python, [python, "-B", "-P", Path(__file__).with_name("worker.py")], env)
