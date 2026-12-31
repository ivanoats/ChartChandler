"""A6 controls specific to a reviewed, open-intake MapSpec.

Derive the optimum from the request and the independently projected source,
never the planner, selected scale, or reported page count.
"""
import json
import math
import re

from ..contracts import canonical, digest, validate
from .atlas import PILOT_PINS, PRACTICE_PINS, PINS, SOURCES, registered, require
from .pipelines import palette

FRAMES = {"overview": [540, 342], "series": [342, 468]}
RENDER_SCALES = (20000, 25000, 30000, 40000)


def _restrictions(request, medium):
    """Reader-facing terms fixed for MapSpec 0.2, independent of the draft builder."""
    answers = request["answers"]
    terms = ["Synthetic test data only. No navigation or publication."]
    if answers.get("stream_review"):
        terms.append("Stream review may adjust labels and leaders, open stop centers in map and key, "
                     "and bring streams to the foreground with an optional pale edge. "
                     "Preserve all features, anchors, type and scale.")
    else:
        terms.append("Only label placement may change during repair.")
    if answers.get("paired_insets"):
        terms.append("Keep the north-up Mill Gate detail at 2x centered and Pine Flats at 8x south. "
                     "Allow one more measured approach on sheet 2, with its own north-up frame, scale and square locator. "
                     "Fit both details in the header. Preserve main map geography, stop labels and scale.")
    elif answers.get("crossing_insets"):
        terms.append("Allow one north-up crossing detail per header, a violet locator and revised header type. "
                     "Enlarge trail, stream and stop geometry 2, 4, 5, 8, 10 or 16 times, centered or framed north or south. "
                     "Keep the main map unchanged.")
    units = "pt" if medium == "print" else "SVG units"
    terms.append(f'Keep the {request["family"]} layout at a reference scale of 1:{request["scale"]:,}. '
                 f'Use {request["page_count"]} of {answers["page_budget"]} available sheets. '
                 f'Preserve every stop and set each stop label at {request["label_pt"]} {units}.')
    return terms


def binding(spec):
    if spec["version"] == "0.1":
        require("reviewed_proposal" not in spec and spec["restrictions"], "Invalid legacy binding")
        raw = spec["restrictions"][-1]
        request = json.loads(raw)
        require(raw == canonical(request).decode(), "Noncanonical legacy binding")
    else:
        require(spec["version"] == "0.2", "Unsupported proposal version")
        request = spec.get("reviewed_proposal")
    require(isinstance(request, dict) and request.get("version") == "planned-1"
            and set(request) == {"version", "answers", "answers_sha256", "proposal_sha256", "family",
                                  "scale", "page_count", "frame_pt", "label_pt", "hatch"}
            and isinstance(request["proposal_sha256"], str)
            and re.fullmatch(r"[0-9a-f]{64}", request["proposal_sha256"]), "Invalid proposal binding")
    answers = validate("intake/requirements", request["answers"], source_slugs=tuple(SOURCES))
    from .print_stages import check_request
    check_request(answers)
    key = digest(answers)
    medium = spec["medium"]
    require(request["answers_sha256"] == key and spec["id"] == f"planned-{key}-{medium}"
            and spec["purpose"] == answers["purpose"] and spec["audience"] == answers["audience"],
            "Wrong reader task or answer hash")
    uri = f'fixtures/{answers["geography"].get("source")}.geojson'
    source, = spec["sources"]
    require(registered(spec, uri) and source["uri"] == uri and source["sha256"] == PINS[uri],
            "Requested geography differs from the pinned source")
    needs = set(answers["needs"])
    delivery = answers.get("medium", "auto")
    if delivery == "auto":
        delivery = "print" if "interactive" not in needs else "both" if "paper" in needs else "web"
    if answers.get("stream_clearance"):
        require(delivery == medium == "print" and "water" in needs
                and SOURCES[answers["geography"]["source"]].group == "standard"
                and not {"imprint", "stream_review", "crossing_insets", "paired_insets"}.intersection(answers),
                "Stream clearance requires a standard print-only water map")
    if "composition" in answers:
        require(answers["composition"] in {"folio", "frieze"} and "edition" in answers,
                "Unknown composition or missing edition")
    if "edition" in answers:
        require(answers["edition"] in {"field", "classic", "transit", "alpine"}
                and answers.get("imprint") == "neutral", "Edition requires a neutral print request")
    if uri in PILOT_PINS or uri in PRACTICE_PINS or answers.get("imprint") == "neutral":
        require(delivery == medium == "print", "Pilot areas and neutral imprints require print only")
    require(medium in {"print", "web"} and delivery in {medium, "both"}
            and not (delivery == "web" and "paper" in needs or delivery == "print" and "interactive" in needs),
            "Wrong delivery for reader")
    profile = ("atlas-ink-v1" if "monochrome" in needs else
               "atlas-heath-v1" if "woodland" in needs else "atlas-survey-v1")
    require(spec["style"]["profile_id"] == profile and spec["style"]["palette"] == palette(answers, profile)
            and request["label_pt"] == (14 if "large_type" in needs else 11)
            and request["hatch"] is ({"monochrome", "woodland"} <= needs),
            "Wrong treatment for reader")
    family = request["family"]
    require(family in FRAMES and request["frame_pt"] == FRAMES[family], "Wrong physical frame")
    require(type(request["page_count"]) is int and 1 <= request["page_count"] <= answers["page_budget"]
            and (family == "series" or request["page_count"] == 1)
            and answers.get("layout", "auto") in ("auto", family)
            and request["scale"] in RENDER_SCALES
            and request["scale"] <= answers.get("max_denominator", 50000)
            and FRAMES[family][0] * 254 * request["scale"] / 720000 >= answers.get("min_width_m", 0),
            "Proposed layout outside sheet, scale or width constraints")
    if medium == "print":
        p = spec["print"]
        expected = (9, 7.25) if family == "overview" else (6, 9)
        require((p["trim_width_in"], p["trim_height_in"]) == expected and p["dpi"] == 300
                and p["bleed_in"] == .125 and p["binding_safe_in"] == .75 and p["other_safe_in"] == .375
                and p["binding_side"] == "left" and p["formats"] == ["PDF", "PNG"] and spec["web"] is None,
                "Incorrect paper specification")
    else:
        require(spec["print"] is None and spec["web"]["keyboard_access"] is True and
                set(spec["web"]["interaction"]) == {"pan", "zoom", "legend", "feature_details"},
                "Incorrect interactive specification")
    if spec["version"] == "0.2":
        require(spec["restrictions"] == _restrictions(request, medium), "Wrong or ambiguous proposal restrictions")
    return request


def expected_layout(request, route):
    answers = request["answers"]
    x0, y0, x1, y1 = route.bounds
    options = []
    for family, (w, h) in FRAMES.items():
        if answers.get("layout", "auto") not in ("auto", family):
            continue
        for scale in RENDER_SCALES:
            # 25.4 mm per 72 pt. Interior margins leave 84% and each
            # successive frame contributes another 80% of its width.
            width, height = (size * 254 * scale / 720000 for size in (w, h))
            if (scale > answers.get("max_denominator", 50000) or width < answers.get("min_width_m", 0)
                    or y1 - y0 > .84 * height):
                continue
            limit = answers["page_budget"] if family == "series" else 1
            for count in range(1, limit + 1):
                if x1 - x0 <= width * (.84 + (count - 1)*.8):
                    options.append((family, scale, count))
                    break
    require(options, "No feasible layout within the sheet, width and scale constraints")
    first, second = (2, 1) if answers.get("priority") == "fewest_pages" else (1, 2)
    expected = min(options, key=lambda o: (o[first], o[second], o[0]))
    require(expected == (request["family"], request["scale"], request["page_count"])
            and type(request["page_count"]) is int, "Layout disagrees with reader constraints or priority")
    return expected


def treatment(sheet, control, palette):
    """Check delivered typography and reconstruct diagonal cuts in frame coordinates."""
    from shapely.geometry import GeometryCollection, MultiLineString

    request = control["request"]
    web = "buttons" in sheet

    def ink(role):
        rgb = palette[role][1:]
        return "rgb(" + ", ".join(map(str, bytes.fromhex(rgb))) + ")" if web else int(rgb, 16)

    for label in sheet["labels"]:
        require(abs(label["size"] - request["label_pt"]) < .05 and label["color"] == ink("ink"),
                f"Wrong stop size or ink for {label['name']}")
    require(sheet["hatched_key"] == request["hatch"], "Woodland key differs from the requested treatment")
    segments = sheet["hatches"]
    if not request["hatch"]:
        require(not segments, "Unexpected woodland hatching")
        return
    if web:
        require(all(color == ink("stream") and abs(weight-.35) < .01 for color, weight in sheet["hatchInk"]),
                "Incorrect hatch ink or stroke")
    # The shared diagonal grid is fixed in projected space. Intersect a
    # frame-wide graticule against original clipped woods independently.
    _, _, w, h = control["frame"]
    phase = control["phase"]
    cuts = MultiLineString([[(0, v + phase), (w, v + phase - w)] for v in range(0, w+h+1, 8)])
    from shapely import get_parts
    wanted = [part for kind, g in control["objects"].values() if kind == "woodland"
              for part in get_parts(g.intersection(cuts)) if part.length]
    length = sum(part.length for part in wanted)
    lines = MultiLineString(segments)
    measured = lines.length
    if web:
        # CSS rounds viewport height to fractional pixels. SVG fits uniformly
        # against the shorter axis. Even a 0.009 pt difference can accumulate
        # over hundreds of cuts. Correct total length only after confirming the
        # root transform independently. Hausdorff distance measures the largest
        # displacement, so it does not accumulate. Keep the displayed positions
        # to catch shifts even when the total length is unchanged.
        fit = min(1, sheet["frame"][3] / h)
        require(math.dist(sheet["frame"], control["frame"]) <= .05
                and math.dist(sheet["viewportLinear"], (fit, 0, 0, fit)) <= 1e-6,
                "Distorted woodland hatch viewport")
        require(len(segments) == len(wanted), "Wrong number of woodland hatch cuts")
        measured /= fit
    require(abs(measured - length) <= .25 and (not length or
            GeometryCollection(wanted).hausdorff_distance(lines) < .025),
            "Wrong or missing woodland hatching")
