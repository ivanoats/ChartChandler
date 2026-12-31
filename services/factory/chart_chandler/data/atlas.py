"""Pinned route atlas sources. Only the registry supplies local filenames."""
import hashlib
import json
import re

from shapely.geometry import GeometryCollection, shape

from ..contracts import BASE_CHECKS, EXTRA_CHECKS, ROOT, validate
from .catalog import CRS, SOURCE_BY_URI, SOURCES, TREATMENTS


def _pins(group):
    return {slug: item["sha256"] for slug, item in SOURCES.items() if item["group"] == group}


CATALOG = _pins("standard")
PILOT_CATALOG = _pins("pilot")
PRACTICE_CATALOG = _pins("practice")
PLANNED_CATALOG = {**CATALOG, **PILOT_CATALOG, **PRACTICE_CATALOG}
PROFILES = {key: item["palette"].copy() for key, item in TREATMENTS.items()}
KINDS = dict(stop="Point", route="LineString", road="LineString", stream="LineString",
             contour="LineString", woodland="Polygon", water="Polygon")
LIMITS = dict(max_cost_usd=0, max_runtime_seconds=1200, max_repairs_per_stage=2, max_repairs_total=5)


def inventory(data):
    if data.get("type") != "FeatureCollection" or "crs" in data:
        raise ValueError("Expected WGS84 GeoJSON")
    geometries, kinds, layers = {}, {}, []
    for item in data["features"]:
        key = item["id"]
        props, geom = item["properties"], item["geometry"]
        kind = props["kind"]
        if (item["type"] != "Feature" or not re.fullmatch("[a-z0-9-]+", key) or key in geometries
                or set(props) != {"kind", "name"} or kind not in KINDS or geom["type"] != KINDS[kind]
                or kind == "stop" and not re.fullmatch("[A-Za-z][A-Za-z -]{0,35}", props["name"])):
            raise ValueError("Invalid atlas feature")
        geometry = shape(geom)
        if (geometry.is_empty or geometry.has_z or not geometry.is_valid or not geometry.is_simple
                or geom["type"] == "Polygon" and geometry.interiors):
            raise ValueError("Invalid atlas geometry")
        geometries[key], kinds[key] = geometry, kind
        role = {"route":"focus", "stop":"reference"}.get(kind, "context")
        layers.append(dict(id=key, source_id="synthetic", role=role, required=True,
                           purpose=f"Show {kind} for trail orientation"))
    if ([k for k,v in kinds.items() if v == "route"] != ["route"]
            or set(kinds.values()) != set(KINDS)):
        raise ValueError("Incomplete atlas layers")
    line = geometries["route"]
    for key, coord in (("route-start", 0), ("route-end", -1)):
        if kinds.get(key) != "stop" or geometries[key].coords[0] != line.coords[coord]:
            raise ValueError("Detached route endpoint")
    if any(not line.covers(geometries[k]) for k in kinds if kinds[k] == "stop"):
        raise ValueError("Off-route stop")
    return layers, list(GeometryCollection(list(geometries.values())).bounds)


def read(slug, root):
    from . import safe_read
    if slug not in PLANNED_CATALOG:
        raise ValueError("Unknown atlas source")
    try:
        raw = safe_read(root, SOURCES[slug]["file"])
    except OSError as exc:
        raise ValueError("Cannot open atlas source safely") from exc
    if hashlib.sha256(raw).hexdigest() != PLANNED_CATALOG[slug]:
        raise ValueError("Wrong atlas digest")
    return raw


def draft(slug, medium, profile="atlas-survey-v1", *, root=ROOT):
    return _draft(slug, medium, profile, read(slug, root))


def _draft(slug, medium, profile, raw):
    from . import LICENSE
    if medium not in ("print", "web") or profile not in PROFILES:
        raise ValueError("Invalid atlas treatment")
    layers, extent = inventory(json.loads(raw))
    source = dict(id="synthetic", uri="fixtures/" + SOURCES[slug]["file"], license=LICENSE,
                  snapshot="atlas-v1", sha256=PLANNED_CATALOG[slug], approval="approved")
    print_job = medium == "print"
    spec = dict(version="0.1", id=f"{slug}-{profile}-{medium}", title=SOURCES[slug]["title"],
                status="draft", synthetic=True, medium=medium,
                purpose="Follow the trail across adjoining sheets and locate every named stop",
                audience="Walkers reading a fictional trail atlas",
                medium_rationale="Read a fixed-scale series" if print_job else "Inspect each sheet offline",
                geography=dict(description="Invented UTM test valley", crs=CRS,
                               extent=extent, tolerance_m=1), sources=[source], layers=layers,
                style=dict(profile_id=profile, palette=PROFILES[profile].copy(), influences=[],
                           principles=["Lead with the trail and preserve every stop name.",
                                       "Keep terrain subordinate to the route."]),
                print=dict(trim_width_in=6, trim_height_in=9, bleed_in=.125, dpi=300,
                           binding_side="left", binding_safe_in=.75, other_safe_in=.375,
                           formats=["PDF","PNG"]) if print_job else None,
                web=None if print_job else dict(interaction=["pan","zoom","legend","feature_details"],
                                                keyboard_access=True),
                acceptance_checks=sorted(BASE_CHECKS | EXTRA_CHECKS[medium] | {"LBL-01"}),
                limits=LIMITS.copy(),
                restrictions=["Synthetic test data only. No navigation or publication.",
                              "Only label placement may change during repair."])
    return validate("mapspec", spec)


def is_trial(spec):
    """Only the atlas adapter reserves the trial ID prefix."""
    return spec["style"]["profile_id"] in PROFILES and spec["id"].startswith("trial-")


def is_planned(spec):
    return spec["style"]["profile_id"] in PROFILES and spec["id"].startswith("planned-")


def has_atlas_records(spec):
    return is_trial(spec) or is_planned(spec)


def atlas_snapshot(spec, root):
    slug = SOURCE_BY_URI.get(spec["sources"][0]["uri"])
    raw = read(slug, root)
    if slug not in CATALOG and (not is_planned(spec) or spec["medium"] != "print"):
        raise ValueError("Pilot sources require a planned print specification")
    if is_planned(spec):
        from ..intake.bridge import resolve
        resolve(spec, root=root)
    elif is_trial(spec):
        from ..contracts import digest
        from ..design.briefs import case_id, draft as brief_draft
        expected = brief_draft(case_id(spec), spec["medium"], root=root)
        if digest(spec) != digest(expected):
            raise ValueError("Draft differs from the registered reading task")
    else:
        expected = _draft(slug, spec["medium"], spec["style"]["profile_id"], raw)
        limits = spec["limits"]
        if (any(limits[k] > upper for k,upper in LIMITS.items())
                or spec != dict(expected, limits=limits)):
            raise ValueError("Atlas draft differs from the registered treatment")
    return validate("source-manifest", dict(
        version="0.1", source=spec["sources"][0], crs=CRS, extent=spec["geography"]["extent"],
        features=sorted(layer["id"] for layer in spec["layers"]))), raw
