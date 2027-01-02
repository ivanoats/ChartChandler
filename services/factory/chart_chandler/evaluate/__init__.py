"""A6 read-only probes. No renderer, planning or worker imports."""
from hashlib import sha256
import json
import math
import subprocess
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from pyproj import Geod, Transformer
from . import pdf as proof

from ..contracts import ROOT, require_web_workspace
from . import paper


def local(directory, name):
    path = directory / name
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or unsafe {name}")
    if path.stat().st_size > 64 * 1024**2:
        raise ValueError(f"oversized {name}")
    return path


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def provenance(spec, root, oracle, artifacts):
    source, = spec["sources"]
    if not (spec["synthetic"] and source["uri"] == oracle["uri"]
            and source["approval"] == "approved" and source["snapshot"] == "v0.1"
            and source["license"] == "Synthetic test data, permitted for project testing"
            and spec["layers"] and all(layer["source_id"] == source["id"] for layer in spec["layers"])):
        raise ValueError("unverified source, license or layer link")
    actual = digest(local(root / "fixtures", Path(oracle["uri"]).name))
    if actual != source["sha256"] or actual != oracle["sha256"]:
        raise ValueError("source hash mismatch")
    if spec["medium"] == "print":
        with proof.open(local(artifacts, "map.pdf")) as pdf:
            text = " ".join(pdf[0].get_text().lower().split())
        if "synthetic test data" not in text:
            raise ValueError("missing PDF attribution")
    return f"{source['snapshot']} {actual}"


def package(artifacts, medium):
    names = ["map.pdf", "map.png", "map.gpkg", "map.qgz"] if medium == "print" else [
        "data.geojson", "brief.json", "index.html"]
    if artifacts.is_symlink():
        raise ValueError("unsafe artifact directory")
    if medium == "print" and any((artifacts / side).exists() for side in ("left", "right")):
        names += [f"{side}/{name}" for side in ("left", "right") for name in names]
    hashes = json.loads(local(artifacts, "run.json").read_text())["sha256"]
    if not set(names).issubset(hashes):
        raise ValueError("missing artifact digest")
    for name, expected in hashes.items():
        parts = Path(name).parts
        if not parts or ".." in parts or Path(name).is_absolute():
            raise ValueError("unsafe manifest path")
        directory = artifacts
        for part in parts[:-1]:
            directory = directory / part
            if directory.is_symlink():
                raise ValueError("unsafe manifest path")
        if digest(local(directory, parts[-1])) != expected:
            raise ValueError(f"hash mismatch for {name}")
    if medium == "print":
        with ZipFile(artifacts / "map.qgz") as archive:
            project, = [i for i in archive.infolist() if i.filename.endswith(".qgs")]
            if project.file_size > 8 * 1024**2:
                raise ValueError("oversized project")
            xml = ElementTree.fromstring(archive.read(project))
        sources = [x.text for x in xml.findall(".//projectlayers/maplayer/datasource")]
        expected = {"./map.gpkg|layername=points", "./map.gpkg|layername=route"}
        if len(sources) != 2 or set(sources) != expected:
            raise ValueError("project must link both local layers using relative paths")
    elif not (artifacts / "index.html").read_text().strip():
        raise ValueError("empty web entry point")
    return f"{len(hashes)} digests match"


def geography(spec, oracle):
    geo = spec["geography"]
    if geo["crs"] != oracle["crs"] or geo["extent"] != oracle["extent"]:
        raise ValueError("unexpected CRS or extent")
    if not 0 < geo["tolerance_m"] <= 1:
        raise ValueError("fixture tolerance exceeds 1 m")
    return f"{geo['crs']} {geo['extent']}"


def web_features(path, oracle, tolerance):
    data = json.loads(path.read_text())
    if data["type"] != "FeatureCollection" or "crs" in data or len(data["features"]) != 3:
        raise ValueError("expected WGS84 route and two stops")
    route = oracle["route"]
    expected = {"route": route, "route-start": [route[0]], "route-end": [route[-1]]}
    geod = Geod(ellps="WGS84")
    for feature in data["features"]:
        key = feature["id"]
        geom = feature["geometry"]
        if (feature["type"] != "Feature" or key != feature["properties"]["id"]
                or geom["type"] != ("LineString" if key == "route" else "Point")):
            raise ValueError("feature type or identity mismatch")
        points = geom["coordinates"] if key == "route" else [geom["coordinates"]]
        for (x, y), (lon, lat) in zip(points, expected.pop(key), strict=True):
            if not (-180 <= x <= 180 and -90 <= y <= 90
                    and geod.inv(x, y, lon, lat)[2] <= tolerance):
                raise ValueError(f"misplaced {key}")
    return "WGS84 route and both stops match"


def browser_unavailable():
    return dict(verdict="unverified", scale="unverified",
                observation="Browser probe unavailable. Check Node, pnpm dependencies and Chromium setup.")


def browser(artifacts):
    require_web_workspace()
    script = ROOT / "tests/acceptance/web.mjs"
    if not (artifacts / "index.html").is_file() or artifacts.is_symlink():
        return {"verdict": "fail", "scale": "unverified", "observation": "No safe web entry point"}
    try:
        result = subprocess.run(["node", str(script), str(artifacts.resolve())],
                                timeout=35, check=True, capture_output=True, text=True)
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return browser_unavailable()


def evaluate(spec: dict, artifacts: Path, root: Path) -> dict:
    """Evaluate a validated synthetic snapshot, never trust reported completion."""
    if spec["medium"] == "web":
        require_web_workspace()
    checks = []

    def probe(key, expected, evidence, observe=None, tolerance="exact"):
        observation, verdict = "Independent evidence pending", "unverified"
        if observe:
            try:
                observation, verdict = observe(), "pass"
            except Exception as error:
                # A corrupt candidate must not bypass remaining independent probes.
                observation, verdict = str(error)[:256] or type(error).__name__, "fail"
        checks.append(dict(id=key, severity="blocking", expected=expected, evidence=evidence,
                           tolerance=tolerance, observation=observation, verdict=verdict))

    medium = spec["medium"]
    if medium in {"print", "web"}:
        controls = json.loads((root / "fixtures/oracles/synthetic.json").read_text())
        geographic = medium == "web" or spec["geography"]["crs"] == "EPSG:4326"
        oracle = controls["web" if geographic else "print"]
        tol = spec["geography"]["tolerance_m"]
        probe("SRC-01", "Approved synthetic snapshot, rights and matching hash", oracle["uri"],
              lambda: provenance(spec, root, oracle, artifacts))
        probe("DEL-01", "Complete package with matching hashes and relative sources", "run.json",
              lambda: package(artifacts, medium))
        if medium == "print":
            pdf = artifacts / "map.pdf"
            p = spec["print"]
            grid = controls["projected" if geographic else "print"]
            probe("GEO-01", f"Approved extent and {grid['crs']}", "map.gpkg",
                  lambda: geography(spec, oracle) + paper.crs(local(artifacts, "map.gpkg"), grid["crs"]))
            probe("GEO-02", "Route and endpoints match controls", "map.gpkg",
                  lambda: paper.features(local(artifacts, "map.gpkg"), grid, tol), f"{tol} m")
            probe("GEO-04", "Measured route agrees with scale and units", pdf.name,
                  lambda: paper.scale(local(artifacts, pdf.name), grid, p), "1 m")
            probe("PRT-01", "Trim centered in full bleed", pdf.name,
                  lambda: paper.boxes(local(artifacts, pdf.name), p), "0.5 pt")
            probe("PRT-02", "Decoded nonblank raster at print dimensions and DPI", "map.png",
                  lambda: paper.raster(local(artifacts, "map.png"), p), "1 px, 0.1 dpi")
            probe("PRT-03", "Title and endpoint labels inside trim-safe region", pdf.name,
                  lambda: paper.layout(local(artifacts, pdf.name), p, spec["title"]))
        else:
            probe("GEO-01", "WGS84 and approved extent", "geography", lambda: geography(spec, oracle))
            probe("GEO-02", "Route and stops match controls", "data.geojson",
                  lambda: web_features(local(artifacts, "data.geojson"), oracle, tol), f"{tol} m")
            result = browser(artifacts)
            for key, expected, value in [
                ("GEO-04", "Variable scale identified", result["scale"]),
                ("WEB-01", "Offline load, attribution, layers, zoom and keyboard", result["verdict"]),
            ]:
                observation = result["observation"]
                if key == "GEO-04" and value != "unverified":
                    observation = "Variable scale label " + ("visible" if value == "pass" else "missing")
                checks.append(dict(id=key, severity="blocking", expected=expected, evidence="browser",
                                   tolerance="exact", observation=observation, verdict=value))
    if medium == "print" and not artifacts.is_symlink() and any((artifacts / side).exists() for side in ("left", "right")):
        probe("GEO-03", "Adjacent sheets align", "left/map.pdf and right/map.pdf",
              lambda: paper.seam(local(artifacts / "left", "map.pdf"),
                                 local(artifacts / "right", "map.pdf"), grid, p, spec["title"]), "1 m")
    else:
        probe("GEO-03", "Adjacent sheets align", "Both rendered sheets required")
    probe("VIS-01", "Owner rubric review", "tests/acceptance/review.md")
    probe("RUN-01", "Repeat and interrupted resume", "Independent run comparison required")
    for key in sorted(set(spec["acceptance_checks"]) - {c["id"] for c in checks}):
        probe(key, "Verified observation", "No probe registered")
    accepted = all(c["verdict"] == "pass" for c in checks)
    return {"version": "0.1", "checks": checks, "accepted": accepted}


def compare_print_runs(primary: Path, repeat: Path) -> dict:
    """Measure repetition only. The worker still needs independent crash evidence."""
    from PIL import Image
    result = dict(id="RUN-01", severity="blocking", verdict="fail", tolerance="exact",
                  expected="Same inputs, GIS features, decoded pixels and PDF render",
                  evidence="run.json, GeoPackage, PNG and PDF rendered at 144 dpi")
    try:
        if primary.samefile(repeat):
            raise ValueError("two distinct runs required")
        controls = json.loads((ROOT / "fixtures/oracles/synthetic.json").read_text())
        inputs = []
        pages = []
        for directory in (primary, repeat):
            manifest = json.loads(local(directory, "run.json").read_text())
            inputs.append([manifest[k] for k in ("spec_sha256", "source_sha256", "design_sha256", "versions")])
            package(directory, "print")
            signatures = {}
            for side in (".", "left", "right"):
                folder = directory / side
                if side != "." and not folder.exists():
                    continue
                geometry = local(folder, "map.gpkg")
                coords = paper.coordinates(geometry)
                oracle = controls["projected" if coords["route"][0][0] < 0 else "print"]
                paper.crs(geometry, oracle["crs"])
                paper.features(geometry, oracle, 1)
                with Image.open(local(folder, "map.png")) as png:
                    pixels = sha256(png.convert("RGBA").tobytes()).hexdigest()
                    size = png.size
                with proof.open(local(folder, "map.pdf")) as pdf:
                    page, = pdf
                    if page.rect.width > 451 or page.rect.height > 667:
                        raise ValueError("unexpected PDF dimensions")
                    rendered = sha256(page.get_pixmap(dpi=144).samples).hexdigest()
                    signatures[side] = (coords, size, pixels, rendered, page.get_text())
            pages.append(signatures)
        if inputs[0] != inputs[1] or pages[0] != pages[1]:
            raise ValueError("inputs, labels or pixels differ")
        result.update(verdict="pass", observation=f"{len(pages[0])} identical sheets. Resume evidence still required.")
    except Exception as error:
        result["observation"] = str(error)[:256] or type(error).__name__
    return result


def compare_media(print_artifacts: Path, web_artifacts: Path) -> dict:
    """Compare delivered feature IDs and positions, including the sheet seam."""
    result = dict(id="GEO-02", severity="blocking", verdict="fail", tolerance="1 m",
                  expected="Shared WGS84 route and both stops",
                  evidence="map.gpkg and data.geojson")
    try:
        controls = json.loads((ROOT / "fixtures/oracles/synthetic.json").read_text())
        database = local(print_artifacts, "map.gpkg")
        geojson = local(web_artifacts, "data.geojson")
        paper.crs(database, "EPSG:3395")
        paper.features(database, controls["projected"], 1)
        web_features(geojson, controls["web"], 1)
        print_points = paper.coordinates(database)
        transform = Transformer.from_crs(4326, 3395, always_xy=True)
        errors = []
        for feature in json.loads(geojson.read_text())["features"]:
            coordinates = feature["geometry"]["coordinates"]
            points = coordinates if feature["id"] == "route" else [coordinates]
            for lonlat, xy in zip(points, print_points[feature["id"]], strict=True):
                errors.append(math.dist(transform.transform(*lonlat), xy))
        if not max(errors) <= 1:
            raise ValueError("cross-medium displacement exceeds 1 m")
        result.update(verdict="pass", observation=f"Five coordinate pairs, maximum error {max(errors):.6g} m")
    except Exception as error:
        result["observation"] = str(error)[:256] or type(error).__name__
    return result
