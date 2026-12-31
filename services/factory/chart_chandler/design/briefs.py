"""Registered synthetic reader tasks. A draft still needs separate approval."""
import json

from ..contracts import ROOT, digest, validate
from ..data.atlas import draft as atlas_draft, read
from ..data.catalog import FRAMES, PROJECTED_CRS, SCALES, TRIALS
from . import registry
from .atlas import layout


def _catalog():
    profiles = {entry["purpose"]: entry for entry in registry.profiles()}
    cases = {}
    for brief in registry.briefs():
        key = brief["id"]
        trial = TRIALS[key]
        denominator = trial["scale"]
        family = "overview" if trial["pages"] == 1 else "series"
        profile = profiles[brief["task"]]
        if denominator not in profile["scales"] or (brief["constraint"] == "grayscale" and not profile["grayscale"]):
            raise ValueError("Profile cannot satisfy the approved task")
        cases[key] = dict(source=brief["source"], task=brief["task"], purpose=brief["purpose"],
                          audience=brief["audience"], profile=profile["profile_id"], scale=denominator,
                          family=family, reason=trial["reason"])
    return cases


# The public catalog is detached. Mutating it cannot change the registered drafts.
CASES = _catalog()


def case_id(spec):
    key = spec["id"].removeprefix("trial-").removesuffix("-" + spec["medium"])
    if key not in TRIALS or spec["id"] != f'trial-{key}-{spec["medium"]}':
        raise ValueError("Unknown reading task")
    return key


def draft(case_id, medium, *, root=ROOT):
    """Pin the reading task, print reference scale and layout before approval."""
    if not isinstance(case_id, str) or case_id not in TRIALS:
        raise ValueError("Unknown reading task")
    case = _catalog()[case_id]
    spec = atlas_draft(case["source"], medium, case["profile"], root=root)
    scale = f'1:{case["scale"]:,}'
    if medium == "print":
        rationale = f'Print this {case["family"]} at {scale}.'
        if case["family"] == "overview":
            spec["print"].update(trim_width_in=9, trim_height_in=7.25)
    else:
        rationale = f'Explore the {case["family"]} offline at variable zoom using the {scale} print frames.'
    spec.update(id=f"trial-{case_id}-{medium}", purpose=case["purpose"], audience=case["audience"],
                medium_rationale=rationale + " " + case["reason"])
    return validate("mapspec", spec)


def plan_for(spec, collection):
    """Fit the registered geography to its budget, keeping print and web windows identical."""
    key = case_id(spec)
    case = _catalog()[key]
    if (digest(spec) != digest(draft(key, spec["medium"])) or
            digest(collection) != digest(json.loads(read(case["source"], ROOT)))):
        raise ValueError("Changed atlas draft or source")
    trial = TRIALS[key]
    budget = trial["pages"]
    frame = FRAMES[case["family"]]["frame_pt"]
    inches = tuple(pt / 72 for pt in frame)
    scales = tuple(n for n in SCALES if inches[0] * .0254 * n >= trial["min_width_m"])
    atlas = layout(collection, spec["geography"]["extent"], frame_in=inches, scales=scales, max_pages=budget)
    atlas["family"] = case["family"]
    if (atlas["crs"] != PROJECTED_CRS or len(atlas["pages"]) != budget
            or any(p["scale"] != trial["scale"] for p in atlas["pages"])):
        raise ValueError("Computed scale or pagination requires a revised brief")
    for page in atlas["pages"]:
        page["frame_pt"] = list(frame)
    return atlas
