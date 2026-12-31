"""Pinned route atlas sources. Only the registry supplies local filenames."""
import hashlib
import json
import re

from shapely.geometry import GeometryCollection, shape

from ..contracts import BASE_CHECKS, EXTRA_CHECKS, ROOT, validate

PILOT_CATALOG = {
    "reed-fen": "16a7601d72cf6b1689a82c1590bc0b7cefb42ddcf18a714a27b89ff820c7b1d1",
    "basalt-cut": "d20c79c88c249b3e633898c9f7d9f6a4a82f65be92ae923e271934947db5fd48",
    "willow-sound": "f9c0c534bcba773665c161f41a43d51b1174c3f2255a40d50efbbeb70d9fbf0b",
    "mica-pass": "721d52142604788363698a2895bade3c539bb11ac62b3fbea2b6a89c3172aaea",
    "tarn-bowl": "1ddb3c5337b21d52ebc51b3a4bfbbf02207aed36b61c13ad35154b493772350c",
    "linden-park": "9c1b2b5366f6de1408035fc8f25fba19194b53c23621eb7dce714265ed0d544e",
    "salt-marsh": "412ee68777bd5cd7b953d9133f57a84dff7f7a942c0e00e71de1c69fe3db43ed",
    "granite-spur": "2040e256bc23c026201d8a84eb8287141f545d93add807de0436832805b81528",
    "silver-braid": "394a8dd32db79623a334297e654c8a7f240bca4ae8cbe8256fee4b72e76caecb",
    "cedar-bench": "7cdf60a975b20873df7e4f5bb1533363616b159a649748b74c313e99330ea1b0",
    "frost-lakes": "0a6a04edd9d0c77678a31fe9a95bc860ea59ed433f2272f72e20bbbb6fb159f4",
    "elm-hills": "a4d272e60c2f19c3b147c3c87d62a72f16811cba59e83365287fb51dc01fb553",
}
CATALOG = {
    "copper-vale": "28dac7e59e98efc70f7c4adf26556a85ed6d453382e396a1237dbe15ad59a961",
    "juniper-wash": "6b3b6a722efb77b067c989e640f795c02d7d3f0e6a2a2dc652816f652ab9f5cc",
}
PRACTICE_CATALOG = {
    "fox-reach": "0298d8728edcd8187e05b3d7c11b4908ff45b2f1fb71dc96d32b85aa262f1bb5",
    "opal-glen": "6069e7949683137b8e4e4ac131c54b700cf5d1079b32659798895ae6d41e77ce",
    "pine-inlet": "6eccf99410fe2dc6a2ffa26d70fc5036bf93c4453bddc3049155c0562e6c8988",
    "birch-beck": "e4720f967e3a6998e1d26cd61721fb153be22f8f9fed9e80f6f2667f30d7e0ba",
}
PLANNED_CATALOG = {**CATALOG, **PILOT_CATALOG, **PRACTICE_CATALOG}
PROFILES = {
    "atlas-survey-v1": dict(paper="#FBF9EE", ink="#183C35", water="#A6D8E0", land="#F4EEDC",
                            route="#B5361D", road="#FFF9E7", stream="#327D96",
                            contour="#BE9E77", woodland="#D4E3C9"),
    "atlas-ink-v1": dict(paper="#FFFFFF", ink="#151515", water="#CCCCCC", land="#FDFDFD",
                         route="#111111", road="#FFFFFF", stream="#555555",
                         contour="#BBBBBB", woodland="#E6E6E6"),
    "atlas-heath-v1": dict(paper="#FAF4EB", ink="#302337", water="#9DCED0", land="#F5E2C6",
                           route="#61245F", road="#FFFDF5", stream="#316780",
                           contour="#BB926B", woodland="#BFCBAB"),
}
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
        raw = safe_read(root, slug+".geojson")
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
    source = dict(id="synthetic", uri=f"fixtures/{slug}.geojson", license=LICENSE,
                  snapshot="atlas-v1", sha256=PLANNED_CATALOG[slug], approval="approved")
    print_job = medium == "print"
    spec = dict(version="0.1", id=f"{slug}-{profile}-{medium}", title=slug.replace("-", " ").title(),
                status="draft", synthetic=True, medium=medium,
                purpose="Follow the trail across adjoining sheets and locate every named stop",
                audience="Walkers reading a fictional trail atlas",
                medium_rationale="Read a fixed-scale series" if print_job else "Inspect each sheet offline",
                geography=dict(description="Invented UTM test valley", crs="EPSG:4326",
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
    slug = next((s for s in PLANNED_CATALOG if spec["sources"][0]["uri"] == f"fixtures/{s}.geojson"), None)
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
        version="0.1", source=spec["sources"][0], crs="EPSG:4326", extent=spec["geography"]["extent"],
        features=sorted(layer["id"] for layer in spec["layers"]))), raw
