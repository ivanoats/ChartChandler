"""Plan from explicit reader constraints. This path has no job or approval authority."""
from copy import deepcopy

from ..contracts import digest, validate, validator
from ..data.catalog import PROJECTED_CRS, RENDER_SCALES, SCALES
from ..data.atlas import CATALOG, PLANNED_CATALOG, PILOT_CATALOG, PRACTICE_CATALOG
from ..design.feasibility import enumerate_layouts
from ..design.registry import profiles
from . import QUESTIONS, _answered

_PROMPTS = {
    "purpose": QUESTIONS["purpose"] + " Use up to 600 characters.",
    "audience": QUESTIONS["audience"] + " Use up to 600 characters.",
    "needs": ("Which reader needs apply? Choose one or more distinct values from orientation, "
              "water, woodland, monochrome, paper, interactive, large_type and offline."),
    "geography": ("Which area should fit? Specify one pinned source (for example, copper-vale or juniper-wash) "
                  "or a WGS84 bbox in west, south, east, north order."),
    "page_budget": "How many map pages are available at most? Choose a whole number from 1 to 6.",
    "medium": "Which delivery is required? Choose auto, print, web or both.",
    "paired_insets": "Enable paired insets with true or omit the field.",
    "crossing_insets": "Enable crossing insets with true or omit the field.",
    "stream_clearance": "Enable stream clearance with true or omit the field.",
    "road_clearance": "Enable road clearance with true or omit the field.",
    "stream_review": "Enable stream review with true or omit the field.",
    "preparation": "Which geographic preparation method should we use, atlas or survey?",
    "lettering": "Which placement method should we use, classic or compositor?",
    "rasterizer": "Which rasterizer should we use, pdfium or poppler?",
    "pipeline": "Which print pipeline should draw the pages, reportlab or press?",
    "inks": "Which set of print colors should we use, standard or alternative?",
    "symbols": "Which stop symbols should we use, round or diamond?",
    "composition": "Which print composition should we use, folio or frieze?",
    "edition": "Choose a print edition from field, classic, transit or alpine.",
    "imprint": "For a print map without publisher marks, specify a neutral imprint.",
    "layout": "Which page shape is required? Choose auto, overview or series.",
    "priority": "Which matters most? Choose detail or fewest_pages.",
    "max_denominator": "What is the largest permitted scale denominator? Use a positive integer.",
    "min_width_m": "What minimum ground width must each frame cover? Use zero or more metres.",
}


def _clearance_questions(answers):
    if answers.get("road_clearance") is True and answers.get("stream_clearance") is not True:
        return ["Road clearance also requires stream clearance. Can you enable both?"]
    if answers.get("stream_clearance") is not True:
        return []
    if {"stream_review", "paired_insets", "crossing_insets"}.intersection(answers):
        return ["Stream clearance cannot use insets or separate stream review. Can you remove those options?"]
    stages = dict(imprint="neutral", pipeline="press", preparation="atlas", lettering="classic", rasterizer="pdfium")
    if stages.keys().isdisjoint(answers):
        return []
    if (any(answers.get(k) != v for k, v in stages.items())
            or answers.get("geography") not in ({"source": "juniper-wash"}, {"source": "copper-vale"})):
        return ["Stream clearance on a print edition requires Juniper Wash or Copper Vale, "
                "the neutral press, atlas preparation, classic lettering and PDFium."]
    return []


def _requirements_questions(answers):
    schema = validator("intake/requirements")
    missing = set(schema.schema["required"]) - answers.keys()
    invalid = {error.path[0] for error in schema.iter_errors(answers) if error.path}
    for key in ("purpose", "audience"):
        if not _answered(answers.get(key)):
            invalid.add(key)
    for key in ("page_budget", "max_denominator"):
        if key in answers and type(answers[key]) is not int:
            invalid.add(key)
    questions = [q for k, q in _PROMPTS.items() if k in missing or k in invalid]
    extra = sorted(answers.keys() - schema.schema["properties"].keys())
    if extra:
        questions.append(f"Can you remove or clarify unsupported fields ({', '.join(extra)})?")
    if not invalid.intersection({"medium", "needs"}) and "needs" in answers:
        if answers.get("medium") == "web" and "paper" in answers["needs"]:
            questions.append("Paper requires print. Can you include both media or change the paper requirement?")
        if answers.get("medium") == "print" and "interactive" in answers["needs"]:
            questions.append("Interaction requires web. Can you include both media or change the interactive requirement?")
    return questions


def _edition_questions(answers):
    questions = []
    stages = ("preparation", "lettering", "rasterizer")
    if any(k in answers for k in stages):
        questions.extend(_PROMPTS[k] for k in (*stages, "pipeline") if k not in answers)
    if not questions and {"pipeline", "inks", "symbols"}.intersection(answers):
        questions.extend(_PROMPTS[k] for k in ("pipeline", "inks", "symbols", "composition") if k not in answers)
    if not questions and "composition" in answers and "edition" not in answers:
        questions.append(_PROMPTS["edition"])
    if not questions and "edition" in answers and answers.get("imprint") != "neutral":
        questions.append("A print edition requires the neutral imprint. Can you use a neutral imprint?")
    if not questions and _medium(answers) != "print":
        if "imprint" in answers or answers["geography"].get("source") in (PILOT_CATALOG.keys() | PRACTICE_CATALOG.keys()):
            questions.append("Neutral imprints and pilot sources support print only. Can you use print?")
    return questions


def _water_questions(answers):
    if answers.get("stream_clearance") and (
            _medium(answers) != "print" or "water" not in answers["needs"]
            or answers["geography"].get("source") not in CATALOG):
        return ["Stream clearance needs a standard print map with water and no separate stream review."]
    if answers.get("stream_review") and (
            _medium(answers) != "print" or "water" not in answers["needs"] or "imprint" in answers
            or "monochrome" in answers["needs"]
            or answers["geography"].get("source") not in {"copper-vale", "juniper-wash"}):
        return ["Stream review needs a standard color print atlas of Copper Vale or Juniper Wash with water."]
    if answers.get("crossing_insets") and (
            not answers.get("stream_review") or answers["geography"].get("source") != "copper-vale"
            or "large_type" not in answers["needs"] or answers["page_budget"] != 2
            or answers.get("priority", "detail") != "detail"):
        return ["Crossing insets need the two-page Copper Vale stream review with large type and detail priority."]
    if answers.get("paired_insets") and not answers.get("crossing_insets"):
        return ["Paired details require crossing insets."]
    return []


def _clarify(answers):
    if not isinstance(answers, dict):
        return ["Can you supply the requirements in one JSON object?"]
    questions = _requirements_questions(answers) or _edition_questions(answers)
    questions.extend(_clearance_questions(answers))
    return questions or _water_questions(answers)


def _medium(answers):
    if answers.get("medium", "auto") != "auto":
        return answers["medium"]
    if "interactive" in answers["needs"]:
        return "both" if "paper" in answers["needs"] else "web"
    return "print"


def _width(layout):
    return layout["frame_pt"][0] / 72 * .0254 * layout["scale"]


def _changes(layout, answers):
    """Each returned edit is necessary for this particular layout to fit."""
    changes = {}
    if answers.get("layout", "auto") not in ("auto", layout["family"]):
        changes["layout"] = layout["family"]
    if layout["page_count"] > answers["page_budget"]:
        changes["page_budget"] = layout["page_count"]
    if layout["scale"] > answers.get("max_denominator", SCALES[-1]):
        changes["max_denominator"] = layout["scale"]
    if _width(layout) < answers.get("min_width_m", 0):
        changes["min_width_m"] = _width(layout)
    return changes


def _tradeoffs(candidates, answers):
    if not candidates:
        return ["The area exceeds every supported frame, even at 1:50,000 with up to six sheets. "
                "Can you split the area or revise its bounds?"]
    options = {}
    for layout in candidates:
        changes = _changes(layout, answers)
        phrases = {
            "layout": f'use the {layout["family"]} layout',
            "page_budget": f'allow {layout["page_count"]} pages',
            "max_denominator": f'allow 1:{layout["scale"]:,}',
            "min_width_m": f'lower the minimum frame width to {_width(layout):,g} m',
        }
        # For the same set of edits prefer fewer extra sheets, then less loss
        # of detail, then the widest retained minimum. Ranking breaks ties.
        cost = (changes.get("page_budget", 0), changes.get("max_denominator", 0),
                -changes.get("min_width_m", 0))
        keys = frozenset(changes)
        if keys not in options or cost < options[keys][0]:
            edits = " and ".join(phrases[k] for k in changes)
            options[keys] = (cost, f"Could you {edits}? That fits the {layout['family']} "
                                  f"at 1:{layout['scale']:,} on {layout['page_count']} "
                                  + ("sheet." if layout["page_count"] == 1 else "sheets."))
    return [options[k][1] for k in sorted(options, key=len)
            if not any(other < k for other in options)][:3]


def _style(needs, route):
    mono = "monochrome" in needs
    treatment = "reproduction" if mono else "woodland" if "woodland" in needs else "crossings"
    profile = next(p for p in profiles() if p["purpose"] == treatment)
    hierarchy = []
    if route:
        hierarchy.append("Lead with a cased trail line. Label every stop and repeat shared stops at joins.")
    if "water" in needs:
        hierarchy.append("Keep streams continuous across crossings. Move labels clear of junctions and shorelines.")
    if "woodland" in needs:
        hierarchy.append("Separate canopy from open ground with a fine edge and a light " +
                         ("hatch." if mono else "woodland tint."))
    if "orientation" in needs or not hierarchy:
        hierarchy.append("Give orientation landmarks first choice of label space and retain a north cue and scale bar.")
    hierarchy.append("Subdue roads and terrain. Omit decorative relief and unverified elevation values.")
    return profile, hierarchy


def _print_reasons(answers):
    if answers.get("stream_clearance") and answers.get("pipeline") == "press":
        # Each MapPlan assumption must fit 1024 characters, including the
        # medium, scale and sheet rationale. Keep this treatment together.
        network = "roads and streams" if answers.get("road_clearance") else "streams"
        return [
            f'Use neutral {answers["edition"]} type and casing, {answers["composition"]} layout, '
            f'{answers["inks"]} inks and {answers["symbols"]} stops. Retain source and safety notices.',
            f"Use atlas geography, classic placement and the PDFium press proof. Keep names clear of {network}. "
            "Check leaders and crossings.",
        ]
    reasons = []
    if answers.get("imprint") == "neutral":
        reasons.append("Omit publisher marks on the sheets and in PDF metadata. Keep the source and safety notices.")
    if "edition" in answers:
        reasons.append(f'Use the {answers["edition"]} print edition for type, trail casing and stop symbols.')
    if answers.get("composition") == "folio":
        reasons.append("Use Folio with the title and grouped key below the map and outlined shores.")
    elif answers.get("composition") == "frieze":
        reasons.append("Use Frieze with the title and key above the map and cased streams.")
    if "preparation" in answers:
        reasons.append(f'Use {answers["preparation"]} geography, {answers["lettering"]} label placement '
                       f'and {answers["rasterizer"]} for the page images.')
    if "pipeline" in answers:
        reasons.append(f'Use the {answers["pipeline"]} vector pipeline and the {answers["inks"]} print palette.')
        reasons.append("Pair diamond stops with dashed contours in both map and key."
                       if answers["symbols"] == "diamond" else "Pair round stops with solid contours in both map and key.")
    if answers.get("stream_clearance"):
        reasons.append("Keep label backgrounds clear of streams where possible. Use short leaders when direct "
                       "placement would obscure water or confuse nearby stops.")
    if answers.get("road_clearance"):
        reasons.append("Keep label backgrounds clear of roads. Prefer short leaders with few road or stream "
                       "crossings. Check the printed sheets for any remaining conflicts.")
    return reasons


def _design(answers, fit, layout):
    needs = answers["needs"]
    source = answers["geography"].get("source")
    profile, hierarchy = _style(needs, source is not None)
    if "pipeline" in answers:
        from ..design.print_inks import palette
        if answers["inks"] == "alternative":
            profile["palette"] = palette(profile["profile_id"])
        profile["sha256"] = digest(dict(base=profile["sha256"], palette=profile["palette"],
                                       treatment={k: answers[k] for k in
                                                  ("edition", "composition", "inks", "symbols", "pipeline",
                                                   "preparation", "lettering", "rasterizer") if k in answers}))
    medium = _medium(answers)
    label = 14 if "large_type" in needs else profile["typography"]["print_pt"]
    order = ("fewest sheets, then finest detail" if answers.get("priority") == "fewest_pages"
             else "finest detail, then fewest sheets")
    reasons = [
        {"print": "A fixed page preserves scale for offline reading. Detail is limited by the frame.",
         "web": "Use an offline interactive map with keyboard zoom and a text index. Scale varies with zoom.",
         "both": "Pair paper with an offline keyboard-accessible map. Keep sheet boundaries in sync as readers zoom."
         }[medium],
        f"Ranked by {order}. Each frame spans {_width(layout):,.1f} m of projected ground at reference size.",
        ("Fit the entire trail and all stops. Surrounding context can extend beyond the frame." if source
         else "Fit the whole requested rectangle. The bounds supply no features or evidence of data rights."),
        ("Use Ink for reproduction. Separate features by shape and weight without relying on color."
         if "monochrome" in needs else
         "Use Heath to distinguish woodland from open ground." if "woodland" in needs else
         "Use Field survey for strong contrast between linear features and the light ground."),
    ]
    if layout["scale"] not in RENDER_SCALES or fit["crs"] != PROJECTED_CRS:
        reasons.append("This scale or projection falls outside the current atlas worker profile. "
                       "It needs separate implementation and verification.")
    if layout["page_count"] > 1:
        reasons.append("Repeat 20% of the frame width at each join so readers can follow features across pages.")
    reasons.extend(_print_reasons(answers))
    if label == 14:
        reasons.append("Increase the reference label target from 11 to 14 pt. Recheck spacing and collisions at delivery size.")
    return dict(**layout, target_path=fit["target_path"], crs=fit["crs"], extent=fit["extent"], medium=medium,
                source_sha256=PLANNED_CATALOG.get(source), profile_id=profile["profile_id"],
                profile_sha256=profile["sha256"], palette=profile["palette"], label_pt=label,
                hierarchy=hierarchy, reasons=reasons)


def propose(answers):
    """Return a detached proposal or specific questions. Never relax a hard constraint."""
    answers = deepcopy(answers)
    result = dict(version="proposal-1", answers=answers, answers_sha256=digest(answers),
                  status="needs_input", questions=_clarify(answers), design=None, alternatives=[],
                  next_steps=["Revise the answers and run intake again. No job has been created."])
    if not result["questions"]:
        try:
            fit = enumerate_layouts(answers["geography"], preparation=answers.get("preparation", "atlas"))
        except ValueError as error:
            result["questions"].append(str(error))
        else:
            keys = ("scale", "page_count") if answers.get("priority", "detail") == "detail" else ("page_count", "scale")
            ranked = sorted(fit["candidates"], key=lambda c: (c[keys[0]], c[keys[1]], c["family"]))
            feasible = [c for c in ranked if not _changes(c, answers)]
            if not feasible:
                result.update(status="blocked", questions=_tradeoffs(ranked, answers))
            elif answers.get("stream_review") and feasible[0]["family"] != "series":
                result["questions"].append("Stream review needs portrait sheets. Can you select the series layout?")
            else:
                design = _design(answers, fit, feasible[0])
                steps = [
                    "Confirm the reader task, required features, omissions and currency with the requester.",
                    "Check renderer support, label fit and legibility at delivery size. These are planning targets only.",
                    "Prepare separate supported MapSpecs for each medium and obtain explicit approval before production.",
                ]
                if not design["source_sha256"]:
                    steps.insert(0, "Identify and verify a source, its accuracy, rights and attribution before mapping this area.")
                result.update(status="proposed", design=design, next_steps=steps,
                              alternatives=[{k: v for k, v in c.items() if k != "pages"} for c in feasible[1:]])
    return validate("intake/proposal", result)
