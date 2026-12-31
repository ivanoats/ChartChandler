"""Pinned, fictional datasets. User input never selects a filesystem path."""
import hashlib
import json
import os
import stat
from pathlib import Path

from pyproj import CRS
from shapely.geometry import LineString, Point, box

from .atlas import PLANNED_CATALOG as PLANNED_CATALOG, PROFILES as ATLAS_PROFILES, atlas_snapshot
from .catalog import FILENAMES
from .guide import ARCHIVE, GUIDES, guide_snapshot
from ..contracts import ROOT, semantics, validate

LICENSE = "Synthetic test data, permitted for project testing"
FIXTURES = {
    "print": ("synthetic-geometry.json", "LOCAL_TEST_METRES", [0, 0, 1000, 1000],
              "b0d4f92bec7870707c2bea379c26d002001f55840fe1f8b334b8d5106cb42430"),
    "web": ("fictional.geojson", "EPSG:4326", [-30.005, 0, -29.995, 0.01],
            "8f74170d54551499fadd8efe39ba7ca5398d82036e8151864bb5778d6f8a9535"),
}


def safe_read(root: Path, name: str) -> bytes:
    atlas = name in FILENAMES
    if not atlas and name != ARCHIVE and name not in {item[0] for item in FIXTURES.values()}:
        raise ValueError("Only pinned filenames are allowed")
    # Open relative to a directory descriptor. Neither component may be a link.
    directory = os.open(root / "fixtures", os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                               dir_fd=directory), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Expected a regular file")
            size = 512*1024 if atlas else 8*1024**2 if name == ARCHIVE else 65536
            return stream.read(size + 1)
    finally:
        os.close(directory)


def snapshot(spec: dict, root: Path = ROOT) -> tuple[dict, bytes]:
    validate("mapspec", spec)
    semantics(spec)
    medium = spec["medium"]
    if not spec["synthetic"] or medium not in FIXTURES:
        raise ValueError("Only synthetic print and geographic web tests are supported")
    if spec["style"]["profile_id"] in ATLAS_PROFILES:
        return atlas_snapshot(spec, root)
    if spec["style"]["profile_id"] in GUIDES:
        return guide_snapshot(spec, root)
    geographic = spec["geography"]["crs"] == "EPSG:4326"
    name, crs, extent, sha = FIXTURES["web" if geographic else medium]
    geo = spec["geography"]
    if geo["crs"] != crs or geo["extent"] != extent or geo["tolerance_m"] != 1:
        raise ValueError("Unsupported geography or tolerance")
    template = "fictional-" + medium if geographic else "synthetic-print"
    model = json.loads((ROOT / "examples" / f"{template}.json").read_bytes())
    for field in ("title", "style", "web", "print", "restrictions", "acceptance_checks"):
        if spec[field] != model[field]:
            raise ValueError(f"Unsupported fixture setting: {field}")
    expected = dict(id="synthetic", uri="fixtures/" + name, license=LICENSE,
                    snapshot="v0.1", sha256=sha, approval="approved")
    if spec["sources"] != [expected]:
        raise ValueError("Source, rights or checksum outside approved fixture policy")
    if [(item["id"], item["required"], item["role"]) for item in spec["layers"]] != [("route", True, "focus")]:
        raise ValueError("Only the required route and its endpoints are supported")
    limits = spec["limits"]
    if (limits["max_cost_usd"] or limits["max_runtime_seconds"] > 1200 or
            limits["max_repairs_per_stage"] > 2 or limits["max_repairs_total"] > 5):
        raise ValueError("Limits exceed local policy")
    try:
        raw = safe_read(root, name)
    except OSError as error:
        raise ValueError("Cannot open pinned fixture safely") from error
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("Source hash mismatch")
    data = json.loads(raw)
    if geographic:
        if not CRS.from_user_input(crs).is_geographic:
            raise ValueError("Expected longitude and latitude")
        geometries = {f["id"]: f["geometry"]["coordinates"] for f in data["features"]}
        route = geometries.pop("route")
        endpoints = geometries
    else:
        route, endpoints = data["route"], data["required_features"]
    line = LineString(route)
    if not line.is_simple or not line.is_valid or not box(*extent).covers(line):
        raise ValueError("Invalid route")
    for key, index in (("route-start", 0), ("route-end", -1)):
        if not Point(endpoints[key]).equals(Point(route[index])):
            raise ValueError("Detached endpoint")
    manifest = dict(version="0.1", source=expected, crs=crs, extent=extent,
                    features=["route", "route-start", "route-end"])
    return validate("source-manifest", manifest), raw
