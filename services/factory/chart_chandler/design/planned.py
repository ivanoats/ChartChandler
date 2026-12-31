"""Rebuild the exact reviewed frame plan before every consumer."""
import json

from ..contracts import ROOT, digest
from ..data.atlas import is_planned, read
from ..intake.bridge import resolve, reviewed_binding


def plan_for(spec, collection):
    if not is_planned(spec):
        from .briefs import plan_for as registered
        return registered(spec, collection)

    proposal = resolve(spec)
    binding = reviewed_binding(spec)
    selected = proposal["design"]
    slug = proposal["answers"]["geography"]["source"]
    if digest(collection) != digest(json.loads(read(slug, ROOT))):
        raise ValueError("Different proposal source")
    if proposal["answers"].get("preparation") == "survey":
        from .survey import project
    else:
        from .atlas import project
    crs, features = project(collection, selected["extent"])
    if crs != selected["crs"]:
        raise ValueError("Different projected CRS")
    pages = [dict(p, frame_pt=selected["frame_pt"]) for p in selected["pages"]]
    return dict(crs=crs, features=features, pages=pages, family=selected["family"], proposal=binding)
