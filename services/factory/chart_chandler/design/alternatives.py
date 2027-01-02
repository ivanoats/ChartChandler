"""Synthesize bounded alternatives for a confirmed, standard print request."""
import json
import re
from math import isfinite

from ..agent_records import budget, eligible
from ..contracts import ROOT, digest
from ..data.atlas import read
from ..intake import propose
from ..intake.bridge import drafts
from ..renderers.print.press import Font, font_names
from .color import delta_e00
from .registry import _lab

# Planning guardrails on unprinted sRGB swatches. These are not calibrated
# measures of readability. The neutral profiles also use hatching for woods.
_MINIMUM = {"ink-paper": 50, "route-paper": 40, "route-stream": 18, "land-woodland": 4, "land-water": 10}
_CASING = {"field": 4.5, "classic": 5.5, "alpine": 5, "transit": 6}
_EMPHASIS = {
    "field": "Use a narrow trail surround to expose more detail beside the trail.",
    "classic": "Trace the dashed center of the trail where several kinds of line meet.",
    "alpine": "Repeat tree symbols in the key and woodland patches to identify cover without color.",
    "transit": "Box each stop name and outline the trail to make the sequence of stops prominent.",
}
_FIXED = {"purpose", "audience", "needs", "page_budget", "geography", "medium",
          "priority", "layout", "min_width_m", "max_denominator", "stream_clearance", "road_clearance"}


_SCOPE = ("family", "scale", "page_count", "frame_pt", "pages", "target_path",
          "crs", "extent", "medium", "source_sha256")
_NEGATIONS = {"no", "not", "never", "without", "avoid", "ignore", "exclude", "don't"}


class _Rejected(Exception):
    """An expected planning failure. Contract or scope errors abort the whole offer."""

    def __init__(self, check, reason):
        self.check = check
        super().__init__(reason)


def _distances(palette):
    labs = {role: _lab(value) for role, value in palette.items()}
    result = {}
    for key in _MINIMUM:
        a, b = key.split("-")
        result[key] = delta_e00(labs[a], labs[b])
    return result


def _preferences(answers):
    """Use explicit needs first. Only break ties with cues about the reading task."""
    needs = answers["needs"]
    words = set(re.findall(r"[\w']+", answers["purpose"].casefold().replace("’", "'")))
    crossing = words.intersection({"crossing", "crossings"}) and words.isdisjoint(_NEGATIONS)
    if "water" in needs and ("woodland" not in needs or crossing):
        return "route-stream", ("field", "classic", "transit")
    if "woodland" in needs:
        return "land-woodland", ("alpine", "field", "classic")
    return "ink-paper", ("transit", "field", "classic")


def _additions(answers, rank, edition, inks, pair):
    # Orthogonal choices. The edition fixes the typefaces and casing. The
    # selected composition, symbol set, type size and inks can vary separately.
    # Lead a crossing or wayfinding sheet with the key. For land cover
    # put the landscape first. The second treatment reverses that order.
    above = pair != "land-woodland"
    if rank == 1:
        above = not above
    elif rank == 2:
        above = edition == "transit"
    diamond = edition == "classic" or (edition == "field" and "water" in answers["needs"])
    additions = dict(imprint="neutral", edition=edition, pipeline="press", inks=inks,
                     composition="frieze" if above else "folio",
                     symbols="diamond" if diamond else "round",
                     preparation="atlas", lettering="classic" if rank == 1 or answers.get("stream_clearance") else "compositor",
                     rasterizer="pdfium")
    # A possible presentation change only. Never report it as the reader's request.
    shared = any(word in answers["audience"].casefold() for word in ("sharing", "low vision", "large print"))
    if "large_type" not in answers["needs"] and rank == (0 if shared else 2):
        additions["needs"] = [*answers["needs"], "large_type"]
    return additions


def _typography(edition, design, composition, title, names):
    faces = font_names(edition)
    title_font, stop_font = Font(faces["Title"]), Font(faces["Strong"])
    if any(stop_font.text_length(name, design["label_pt"]) + 8 > design["frame_pt"][0] for name in names):
        raise _Rejected("type", "A stop name exceeds the width of the frame.")
    # The press title shrinks to its available column. Check and report its
    # effective size, not just the requested size of the face.
    frame_width = design["frame_pt"][0]
    width, target = (frame_width - 176, 30) if composition == "folio" else (frame_width * .54, 21)
    title_pt = min(target, width / title_font.text_length(title, 1))
    if title_pt < design["label_pt"]:
        raise _Rejected("type", "The fitted title is smaller than the stop names.")
    return dict(stop_face=faces["Strong"], stop_type_pt=design["label_pt"],
                title_face=faces["Title"], title_pt=round(title_pt, 2))


def _option(original, trial, additions, pair, names):
    design = trial["design"]
    spec, = drafts(trial, version="0.2")
    if any(spec[k] != original[k] for k in ("title", "sources", "geography", "layers", "purpose", "audience", "limits")):
        raise ValueError("Design option would change the approved scope")
    separation = _distances(design["palette"])
    for key, floor in _MINIMUM.items():
        if not isfinite(separation[key]) or separation[key] < floor:
            raise _Rejected("color", f"{key} requires a finite separation of at least {floor} ΔE00.")
    edition, composition = additions["edition"], additions["composition"]
    type_info = _typography(edition, design, composition, spec["title"], names)
    treatment = dict(family=design["family"], composition=composition, edition=edition,
                     sheets=design["page_count"], scale=design["scale"], palette=design["profile_id"],
                     inks=additions["inks"], **type_info, trail_pt=2.5, casing_pt=_CASING[edition],
                     stream_pt=1.1, stop_symbol=additions["symbols"], emphasis=design["hierarchy"],
                     labels="all stops", lettering=additions["lettering"])
    role = {"route-stream": "trail and stream", "land-woodland": "open land and woodland",
            "ink-paper": "text and paper"}[pair]
    placement = ("Try direct labels first." if additions["lettering"] == "classic"
                 else "Balance adjacent names together.")
    caution = ("Check the stream contact report for covered crossings." if "water" in trial["answers"]["needs"]
               else "Repeat shared stops at sheet joins." if design["page_count"] > 1
               else "Check for clusters at the overview scale.")
    reasons = dict(
        composition=("Group the key below the frame and outline the shores for comparison with land cover."
                     if composition == "folio" else "Place the key above the frame and case streams against nearby fills."),
        palette=f"Separate {role} by {separation[pair]:.1f} ΔE00 in the reference colors.",
        type=("Use 14 pt stop names for larger lettering. Leave extra space around longer names."
              if design["label_pt"] == 14 else "Set names at 11 pt to leave space around nearby trail features."),
        line_weights=f"Surround the 2.5 pt trail with {_CASING[edition]} pt of casing to separate it from 1.1 pt streams.",
        symbols=("Pair diamond stops with dashed contours to distinguish them from streams."
                 if additions["symbols"] == "diamond" else "Keep round stops distinct from angular bends in the trail."),
        emphasis=_EMPHASIS[edition],
        labels=f"Keep every stop. {placement} {caution}")
    if trial["answers"].get("stream_clearance"):
        roads = trial["answers"].get("road_clearance", False)
        treatment["clearance"] = "roads-and-streams" if roads else "streams"
        reasons["labels"] = ("Keep every stop. Fit names around roads and streams. Check short leaders and split names."
                             if roads else "Keep every stop. Place names clear of streams. Check each leader and nearby road.")
    if "needs" in additions:
        reasons["type"] = "Large type is a suggestion beyond the brief. " + reasons["type"]
    return dict(treatment=treatment, reasons=reasons, delta_e00=separation, proposed_additions=additions,
                omissions=[], spec=spec, spec_sha256=digest(spec),
                repair=dict(moves=["alternates", "leaders"], attempts=budget(spec)))


def candidates(proposal, *, rejections=None):
    """Offer up to three ranked, fully bound edits. Never issue an approval."""
    if rejections is None:
        rejections = []
    originals = drafts(proposal, version="0.2")
    answers, design = proposal["answers"], proposal["design"]
    source = answers["geography"].get("source")
    if (len(originals) != 1 or not eligible(originals[0]) or source not in {"juniper-wash", "copper-vale"}
            or answers.keys() - _FIXED):
        raise ValueError("Choose a standard print-only Copper Vale or Juniper Wash brief "
                         "without edition overrides or separate stream review")
    names = [feature["properties"]["name"] for feature in json.loads(read(source, ROOT))["features"]
             if feature["properties"]["kind"] == "stop"]
    pair, editions = _preferences(answers)
    recipes = {}
    for rank, edition in enumerate(editions):
        available = []
        for inks in ("standard", "alternative"):
            additions = _additions(answers, rank, edition, inks, pair)
            trial = propose(answers | additions)
            if trial["status"] != "proposed":
                rejections.append(dict(edition=edition, inks=inks, check="planning",
                                       reason=" ".join(trial["questions"]) or trial["status"]))
                continue
            for key in _SCOPE:
                if trial["design"][key] != design[key]:
                    raise ValueError(f"Design option would change the approved scope ({key})")
            try:
                available.append(_option(originals[0], trial, additions, pair, names))
            except _Rejected as error:
                rejections.append(dict(edition=edition, inks=inks, check=error.check, reason=str(error)))
        if available:
            # Include the other qualified palette on one option for comparison.
            available.sort(key=lambda row: row["delta_e00"][pair], reverse=True)
            choice = available[-1] if rank == 1 else available[0]
            if choice["delta_e00"][pair] < available[0]["delta_e00"][pair]:
                choice["reasons"]["palette"] += (
                    " Try lower separation for comparison. Both palettes pass the color checks.")
            recipes[edition] = choice
    if not recipes:
        raise ValueError("No print treatment passed the color and layout checks")
    return recipes
