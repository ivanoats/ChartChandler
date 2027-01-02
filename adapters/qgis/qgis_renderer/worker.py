# SPDX-License-Identifier: GPL-3.0-only
"""Run one validated batch in a private, empty artifact directory."""
import json
import os
from pathlib import Path
import re
import shutil
import sys

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from qgis.core import Qgis, QgsApplication

from typefaces import REPORT

PROTOCOL = "map-batch-1"
QGIS_VERSION = "4.4.1-Auckland"


def read_inputs(job, expected):
    if job["inputs"] != expected:
        raise ValueError("Expected fixed relative input names")
    for name in expected:
        path = Path(name)
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"Unsafe input {name}")


def prepare(job, output):
    if job["protocol"] != PROTOCOL:
        raise ValueError("Unsupported protocol")
    operation = job["operation"]
    if operation == "study":
        read_inputs(job, [])
        sys.path.insert(0, str(CODE / "larchwater"))
        from study import main
        return main
    if operation == "plates":
        read_inputs(job, ["larchwater.gpkg", "elevation.tif", "background.png"])
        plan = job["layout"]
        if (job["crs"] != "LOCAL_TEST_METRES" or plan["medium"] not in ("print", "web")
                or plan["scale"] != 40000 or plan["edition"] not in (1, 2) or plan["frame_in"] != [4.8, 6.8]):
            raise ValueError("Unsupported guide layout")
        for name in job["inputs"]:
            shutil.copyfile(name, output / name)
        from guide_native import plates
        return lambda: plates(plan)
    if operation != "sheet":
        raise ValueError("Unsupported operation")
    crs = job["crs"]
    if crs == "LOCAL_TEST_METRES":
        name, title, scale = "geometry.json", "Synthetic river test", 10000
    elif crs == "EPSG:4326":
        name, title, scale = "geometry.geojson", "Meridian Reach", 12500
    else:
        raise ValueError("Unsupported CRS")
    read_inputs(job, [name])
    if (job["title"] != title or job["scale"] != scale or job["sheet"] not in ("overview", "left", "right")
            or job["layout"]["dpi"] != 300 or not all(re.fullmatch("#[0-9a-fA-F]{6}", job["palette"][k])
                                                     for k in ("forest", "sage", "charcoal"))):
        raise ValueError("Unsupported sheet")
    spec = dict(title=title, geography=dict(crs=crs, extent=job["extent"]),
                print=job["layout"], style=dict(palette=job["palette"]))
    geometry = json.loads(Path(name).read_bytes())
    from native import render
    return lambda: render(spec, geometry, job["sheet"])


def main():
    if Qgis.QGIS_VERSION != QGIS_VERSION:
        raise RuntimeError(f"Expected QGIS {QGIS_VERSION}, found {Qgis.QGIS_VERSION}")
    job = json.loads(Path("job.json").read_bytes())
    output = Path.cwd() / "artifacts"
    output.mkdir()
    run = prepare(job, output)
    os.chdir(output)
    app = QgsApplication([], False)
    app.initQgis()
    try:
        versions = run()
    finally:
        app.exitQgis()
    versions.update(REPORT, renderer="1.1.0")
    files = sorted(p.name for p in output.iterdir() if p.is_file())
    with (output.parent / "result.json").open("x") as handle:
        json.dump(dict(protocol=PROTOCOL, operation=job["operation"], versions=versions, files=files), handle)


if __name__ == "__main__":
    main()
