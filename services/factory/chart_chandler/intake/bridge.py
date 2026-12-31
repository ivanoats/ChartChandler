"""Rebuild a reviewed proposal from its answers before issuing or using a draft."""
import json

from ..contracts import ROOT, canonical, digest, validate
from ..data.atlas import PLANNED_CATALOG, draft
from ..data.catalog import PROJECTED_CRS, RENDER_SCALES
from . import propose


def _rebuild(answers):
    try:
        return propose(validate("intake/requirements", answers))
    except RecursionError as error:
        raise ValueError("Invalid nested intake requirements") from error


def _eligible(proposal):
    if proposal["status"] != "proposed" or proposal["questions"]:
        raise ValueError("Resolve all intake questions before preparing MapSpecs")
    design = proposal["design"]
    slug = proposal["answers"]["geography"].get("source")
    if slug not in PLANNED_CATALOG or design["source_sha256"] != PLANNED_CATALOG[slug]:
        raise ValueError("A pinned atlas source with verified rights is required. Bounds alone are advisory.")
    if design["crs"] != PROJECTED_CRS or design["scale"] not in RENDER_SCALES:
        raise ValueError("The proposed projection or scale is outside the atlas worker profile")
    if proposal["answers"].get("stream_review") and design["family"] != "series":
        raise ValueError("Stream review requires portrait series sheets")
    if proposal["answers"].get("crossing_insets") and (design["scale"], design["page_count"]) != (20000, 2):
        raise ValueError("Crossing insets require two 1:20,000 sheets")
    if design["label_pt"] not in (11, 14):
        raise ValueError("Unsupported stop label size")
    return ("print", "web") if design["medium"] == "both" else (design["medium"],)


def _draft(proposal, medium, root, version):
    answers, design = proposal["answers"], proposal["design"]
    spec = draft(answers["geography"]["source"], medium, design["profile_id"], root=root)
    if medium == "print" and design["family"] == "overview":
        spec["print"].update(trim_width_in=9, trim_height_in=7.25)

    # Each sibling carries the same immutable
    # request and fingerprint, including the alternatives presented for review.
    binding = dict(version="planned-1", answers=answers, answers_sha256=proposal["answers_sha256"],
                   proposal_sha256=digest(proposal), family=design["family"], scale=design["scale"],
                   page_count=design["page_count"], frame_pt=design["frame_pt"], label_pt=design["label_pt"],
                   hatch={"monochrome", "woodland"}.issubset(answers["needs"]))
    scale = f'1:{design["scale"]:,}'
    reference = (f"Print at {scale}." if medium == "print"
                 else f"Use the {scale} reference frames offline with variable zoom.")
    spec.update(id=f'planned-{binding["answers_sha256"]}-{medium}', purpose=answers["purpose"],
                audience=answers["audience"], medium_rationale=reference + " " + " ".join(design["reasons"]))
    spec["style"]["palette"] = design["palette"].copy()
    spec["style"]["principles"] = design["hierarchy"].copy()
    unit = "pt" if medium == "print" else "SVG units"
    size = f'{design["label_pt"]} {unit}'
    if answers.get("stream_review"):
        spec["restrictions"].remove("Only label placement may change during repair.")
        spec["restrictions"].append(
            "Stream review may adjust labels and leaders, open stop centers in map and key, "
            "and bring streams to the foreground with an optional pale edge. Preserve all features, anchors, type and scale.")
    if answers.get("paired_insets"):
        spec["restrictions"].append(
            "Keep the north-up Mill Gate detail at 2x centered and Pine Flats at 8x south. "
            "Allow one more measured approach on sheet 2, with its own north-up frame, scale and square locator. "
            "Fit both details in the header. Preserve main map geography, stop labels and scale.")
    elif answers.get("crossing_insets"):
        spec["restrictions"].append(
            "Allow one north-up crossing detail per header, a violet locator and revised header type. "
            "Enlarge trail, stream and stop geometry 2, 4, 5, 8, 10 or 16 times, centered or framed north or south. Keep the main map unchanged.")
    spec["restrictions"].append(
        f'Keep the {design["family"]} layout at a reference scale of {scale}. '
        f'Use {design["page_count"]} of {answers["page_budget"]} available sheets. '
        f'Preserve every stop and set each stop label at {size}.')
    if version == "0.1":
        spec["restrictions"].append(canonical(binding).decode())
    elif version == "0.2":
        spec.update(version=version, reviewed_proposal=json.loads(canonical(binding)))
    else:
        raise ValueError("Unsupported MapSpec version")
    return validate("mapspec", spec)


def drafts(proposal: dict, *, root=ROOT, version="0.1") -> list[dict]:
    """Produce detached, unregistered MapSpecs in print then web order."""
    validate("intake/proposal", proposal)
    expected = _rebuild(proposal["answers"])
    if canonical(proposal) != canonical(expected):
        raise ValueError("Proposal changed or expired. Replan and review the current recommendation.")
    return [_draft(expected, medium, root, version) for medium in _eligible(expected)]


def reviewed_binding(spec: dict) -> dict:
    """Read only the binding location defined by this MapSpec version."""
    if spec["version"] == "0.2":
        return spec["reviewed_proposal"]
    if spec["version"] != "0.1":
        raise ValueError("Unsupported MapSpec version")
    try:
        binding = json.loads(spec["restrictions"][-1])
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid planned MapSpec binding") from error
    if not isinstance(binding, dict) or binding.get("version") != "planned-1" or "answers" not in binding:
        raise ValueError("Missing planned MapSpec binding")
    return binding


def resolve(spec: dict, *, root=ROOT) -> dict:
    """Return the current proposal only if every field of this sibling still matches."""
    validate("mapspec", spec)
    binding = reviewed_binding(spec)
    proposal = _rebuild(binding["answers"])
    if (spec["medium"] not in _eligible(proposal)
            or canonical(spec) != canonical(_draft(proposal, spec["medium"], root, spec["version"]))):
        raise ValueError("MapSpec differs from the current proposal")
    return proposal
