"""Strictly local, content-addressed San Juan County orientation data."""
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import stat

from shapely import box, from_geojson
from shapely.errors import GEOSException

from ..contracts import ROOT, digest_bytes

LICENSE = "U.S. public domain · 17 USC 105 · Census source acknowledgment required"
CREDIT = "Source · U.S. Census Bureau, 2025 TIGER/Line® · San Juan County, WA"
TRADEMARK = "TIGER/Line® is a registered trademark of the U.S. Census Bureau."
WARNING = "For orientation only. Not for navigation or schedules."
DATA_SHA256 = "7c786afea2b551a27b908e9c5a27a10a245c9c4b2b63b2010c6cac11bc2b328f"
PROVENANCE_SHA256 = "a1e6c2ff71d092fbc22e7567275265cdb931a3ee44e09330d665063320bfc987"
TERMINALS = {
    "friday-harbor": "Friday Harbor",
    "orcas": "Orcas",
    "shaw": "Shaw",
    "lopez": "Lopez",
}


def validate_collection(collection):
    """Require the complete network in one 2D RFC 7946 longitude/latitude collection."""
    types = {"land": "MultiPolygon", "crossing": "MultiLineString", **dict.fromkeys(TERMINALS, "Point")}
    if (not isinstance(collection, dict) or set(collection) != {"type", "features"}
            or collection["type"] != "FeatureCollection" or not isinstance(collection["features"], list)
            or len(collection["features"]) != len(types)):
        raise ValueError("Expected one RFC 7946 collection with six features and no CRS overrides")
    geometries = {}
    for feature in collection["features"]:
        if (not isinstance(feature, dict) or set(feature) != {"type", "id", "geometry", "properties"}
                or feature["type"] != "Feature"):
            raise ValueError("Unexpected feature or CRS override")
        key, props, geom = feature["id"], feature["properties"], feature["geometry"]
        if (not isinstance(key, str) or key not in types or key in geometries
                or not isinstance(geom, dict) or set(geom) != {"type", "coordinates"}
                or geom["type"] != types[key] or not isinstance(props, dict)):
            raise ValueError("Unexpected feature ID, geometry or CRS override")
        if key in TERMINALS:
            name = props.get("name")
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z]+(?:[ -][A-Za-z]+)*", name):
                raise ValueError("Missing or unsupported terminal label. Review its script and typography.")
            expected = {"kind": "terminal", "name": TERMINALS[key]}
        else:
            expected = {"kind": key}
        if props != expected:
            raise ValueError("Unregistered feature properties")
        try:
            g = from_geojson(json.dumps(geom, allow_nan=False))
        except (TypeError, ValueError, GEOSException) as exc:
            raise ValueError("Malformed feature coordinates") from exc
        if (g.is_empty or g.has_z or g.has_m or not g.is_valid or not g.is_simple
                or any(part.is_empty for part in getattr(g, "geoms", ()))
                or not box(-123.1, 48.50, -122.8, 48.63).covers(g)):
            raise ValueError("Invalid geometry or coordinates outside the San Juan frame")
        geometries[key] = g
    lines = geometries["crossing"]
    ends = Counter(line.coords[i] for line in lines.geoms for i in (0, -1))
    if ({p for p, degree in ends.items() if degree == 1}
            != {geometries[k].coords[0] for k in TERMINALS} or len(lines.geoms) != 12
            or not lines.disjoint(geometries["land"])):
        raise ValueError("Invalid crossing topology or detached terminal")


def _read(directory, name, limit, pin):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            raise ValueError(f"Invalid or oversized file {name}")
        raw = stream.read(limit + 1)
    if len(raw) > limit or digest_bytes(raw) != pin:
        raise ValueError(f"Wrong digest for {name}")
    return raw


def load(root: Path = ROOT) -> tuple[bytes, bytes]:
    """Check both file pins before parsing either. Never accept a caller-supplied filename."""
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    try:
        with ExitStack() as files:
            fixtures = os.open(root / "fixtures", flags)
            files.callback(os.close, fixtures)
            public = os.open("public", flags, dir_fd=fixtures)
            files.callback(os.close, public)
            data = _read(public, "san-juan.geojson", 512 * 1024, DATA_SHA256)
            provenance = _read(public, "san-juan.provenance.json", 16 * 1024, PROVENANCE_SHA256)
    except OSError as exc:
        raise ValueError("Cannot read the pinned San Juan files safely") from exc
    meta = json.loads(provenance)
    if (meta["data_sha256"], meta["license"], meta["credit"], meta["trademark"], meta["warning"]) != (
            DATA_SHA256, LICENSE, CREDIT, TRADEMARK, WARNING):
        raise ValueError("San Juan source and provenance disagree")
    validate_collection(json.loads(data))
    return data, provenance
