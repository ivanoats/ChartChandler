"""Plan presentation while preserving approved geography, source and style."""
from ..data.guide import GUIDES
from ..data.atlas import PROFILES as ATLAS_PROFILES, has_atlas_records

PROFILES = {
    "river-muted-v1": "Quiet land tones with a dark route and subdued context.",
    "contrast-v1": "Heavy outlines, generous labels and distinct endpoint shapes for low vision.",
    "monochrome-v1": "Line weight, stipple and open symbols for grayscale reproduction.",
}

ROLE_ORDER = {"focus": 0, "reference": 1, "context": 2}


def _layout(spec):
    medium = spec["medium"]
    if medium == "print":
        p = spec["print"]
        if p["binding_side"] not in {"left", "right"}:
            raise ValueError("Choose a binding side before layout")
        if (p["binding_safe_in"] + p["other_safe_in"] >= p["trim_width_in"]
                or 2 * p["other_safe_in"] >= p["trim_height_in"]):
            raise ValueError("Margins leave no room for a map")
        return (
            f"Trim {p['trim_width_in']} × {p['trim_height_in']} in with {p['bleed_in']} in bleed. "
            f"Keep essential marks {p['binding_safe_in']} in from the {p['binding_side']} binding edge "
            f"and {p['other_safe_in']} in from other trim edges. "
            "Use the same scale and symbol sizes at adjacent sheet edges."
        )
    if medium == "web":
        if not spec["web"]["keyboard_access"]:
            raise ValueError("The web map must have keyboard access")
        return ("Fit the approved extent on first load. Provide keyboard controls, a text feature list, "
                "a legend, attribution and a variable scale indicator.")
    raise ValueError("Layout planning currently supports print and web only")


def plan(spec: dict, manifest: dict) -> dict:
    """Map layer IDs to the single frozen source by exact feature ID."""
    source = manifest["source"]
    if (manifest["version"] != "0.1" or source["approval"] != "approved"
            or spec["sources"] != [source] or manifest["crs"] != spec["geography"]["crs"]
            or manifest["extent"] != spec["geography"]["extent"]):
        raise ValueError("Source or geography differs from the reviewed brief")
    available = set(manifest["features"])
    if len(available) != len(manifest["features"]):
        raise ValueError("Duplicate feature identity")
    layers = spec["layers"]
    if len({layer["id"] for layer in layers}) != len(layers):
        raise ValueError("Duplicate layer identity")

    hierarchy, omissions = [], []
    for layer in sorted(layers, key=lambda item: ROLE_ORDER[item["role"]]):
        name = layer["id"]
        if layer["source_id"] != source["id"]:
            raise ValueError("Layer references an unverified source")
        if name not in available:
            if layer["required"]:
                raise ValueError(f"Required layer unavailable: {name}")
            omissions.append(f"{name} is optional and absent from the frozen source.")
            continue
        hierarchy.append(name)
    if not hierarchy:
        raise ValueError("No eligible layers")
    if "route" in hierarchy and not {"route-start", "route-end"}.issubset(available):
        raise ValueError("Both route endpoints are required")

    style = spec["style"]
    principles = [
        *style["principles"],
        f"Lead with {hierarchy[0]}. Reduce background contrast before reducing label size.",
        "Separate essential symbols by shape or line weight as well as color. Keep attribution legible.",
    ]
    if "route" in hierarchy:
        principles.append("Distinguish the start and end. Keep the route visible against both land and water.")
    if style["profile_id"] in PROFILES:
        principles.append(PROFILES[style["profile_id"]])
    if style["profile_id"] in ATLAS_PROFILES:
        layout = ("North-up sequence with 20% overlap and a common scale. "
                  "Alternate binding margins on paper. Use the same windows on screen.")
        if has_atlas_records(spec):
            layout = spec["medium_rationale"]
        generalization = ("Clip linework to the sheet. Retain each named stop on at least one sheet. "
                          "Try alternate positions and leaders before escalating label conflicts.")
    elif style["profile_id"] in GUIDES:
        # This template needs the guide source contract and is not a general interview option.
        principles.append("Use cream trail casings over relief, 40 m contours and heavier 200 m index lines.")
        layout = ("Eight pages. Alternate binding margins and join the west and east sheets at the spine."
                  if spec["medium"] == "print" else
                  "Fit the route. Link the profile, keyboard controls, legend and scale to the local grid.")
        generalization = ("Keep source geometry. Thin the overview to landmarks, roads, water and terrain. "
                          "Label detail sheets independently with common line weights across the join.")
    else:
        layout = _layout(spec)
        generalization = ("Retain every eligible feature and vertex at this data volume. "
                          "Move labels to avoid collisions. Keep original geometry and shared edge coordinates.")
    return {
        "version": "0.1", "profile": style["profile_id"], "palette": dict(style["palette"]),
        "hierarchy": hierarchy, "omissions": omissions, "principles": principles,
        "layout": layout,
        "generalization": generalization,
    }
