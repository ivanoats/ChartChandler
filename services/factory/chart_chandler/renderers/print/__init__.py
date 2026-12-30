"""S4 adapter for pinned local and WGS84 fixtures. Call only after source and rights checks."""
import hashlib
import json
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile

from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from ..batch import renderer, run_batch

GEOMETRY_HASH = "125f1de6dd8476ac75de4ebcfbfd172b28107001e6a37af49a49cafc47608de4"
GEOJSON_HASH = "955f34abec80194629cf591f9f525249277fab4194a5d9041b0fe2295b0c1d5d"


def _check(spec, geometry, geographic):
    # This layout is calibrated to a fixed fixture family. Never evaluate free-form
    # labels as QGIS expressions or silently adapt unsupported page settings.
    p = spec["print"] or {}
    if geographic:
        crs, extent = "EPSG:4326", [-30.005, 0, -29.995, 0.01]
        title, digest = "Meridian Reach", GEOJSON_HASH
    else:
        crs, extent = "LOCAL_TEST_METRES", [0, 0, 1000, 1000]
        title, digest = "Synthetic river test", GEOMETRY_HASH
    if not (
        spec["synthetic"] is True and spec["medium"] == "print"
        and spec["geography"]["crs"] == crs
        and spec["geography"]["extent"] == extent
        and spec["title"] == title
        and [layer["id"] for layer in spec["layers"]] == ["route"]
        and hashlib.sha256(json.dumps(geometry, sort_keys=True).encode()).hexdigest() == digest
        and p.get("binding_side") in ("left", "right")
        and (p["trim_width_in"], p["trim_height_in"], p["bleed_in"]) == (6, 9, 0.125)
        and (p["binding_safe_in"], p["other_safe_in"], p["dpi"]) == (0.75, 0.375, 300)
        and set(p["formats"]) == {"PDF", "PNG", "QGZ"}
        and all(re.fullmatch("#[0-9a-fA-F]{6}", spec["style"]["palette"][key])
                for key in ("forest", "sage", "charcoal"))
    ):
        raise ValueError("Only the fixed 6×9 synthetic print fixture is supported")


def _boxes(source, target, config):
    writer = PdfWriter()
    page = writer.add_page(PdfReader(source).pages[0])
    inset = config["bleed_in"] * 72
    width, height = (config[f"trim_{axis}_in"] * 72 for axis in ("width", "height"))
    expected = [0, 0, width + 2 * inset, height + 2 * inset]
    if list(page.mediabox) != expected:
        raise ValueError("QGIS page does not match approved dimensions")
    page.bleedbox = RectangleObject(expected)
    page.trimbox = RectangleObject([inset, inset, width + inset, height + inset])
    writer.write(target)


def _export(executable, spec, geometry, output, wait_process, sheet):
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        directory = Path(stage).resolve()
        geographic = spec["geography"]["crs"] == "EPSG:4326"
        name = "geometry.geojson" if geographic else "geometry.json"
        (directory / name).write_text(json.dumps(geometry, allow_nan=False))
        job = dict(operation="sheet", inputs=[name], title=spec["title"], sheet=sheet,
                   crs=spec["geography"]["crs"], extent=spec["geography"]["extent"],
                   scale=12500 if geographic else 10000, palette=spec["style"]["palette"],
                   layout={k: v for k, v in spec["print"].items() if k != "formats"})
        work, versions = run_batch(executable, directory, job,
                                   ["map.pdf", "map.png", "map.qgz", "map.gpkg"],
                                   wait_process=wait_process)
        with ZipFile(work / "map.qgz") as archive:
            xml = archive.read("map.qgs")
            if str(directory).encode() in xml or b"saveUser=" in xml:
                raise RuntimeError("Nonportable QGIS project")
        _boxes(work / "map.pdf", output / "map.pdf", spec["print"])
        for ext in ("png", "gpkg", "qgz"):
            (work / f"map.{ext}").rename(output / f"map.{ext}")
        return versions


def render(spec: dict, geometry: dict, output: Path, *, wait_process=None) -> dict:
    """Render into an empty, caller-owned staging directory. Does not approve or publish."""
    return _render(spec, geometry, output, wait_process, geographic=False)


def render_geographic(spec: dict, geometry: dict, output: Path, *, wait_process=None) -> dict:
    """Render the WGS84 Meridian Reach fixture through a local EPSG:3395 layout."""
    return _render(spec, geometry, output, wait_process, geographic=True)


def _render(spec, geometry, output, wait_process, *, geographic):
    _check(spec, geometry, geographic)
    if output.is_symlink() or any(output.iterdir()):
        raise ValueError("Expected an empty staging directory")
    executable = renderer("sheet")
    # A cancelled pair must never leave a lone overview or one facing sheet.
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        bundle = Path(stage) / "sheets"
        bundle.mkdir()
        versions = _export(executable, spec, geometry, bundle, wait_process, "overview")
        for sheet in ("left", "right"):
            directory = bundle / sheet
            directory.mkdir()
            if _export(executable, spec, geometry, directory, wait_process, sheet) != versions:
                raise RuntimeError("QGIS changed during export")
        bundle.replace(output)
    return versions
