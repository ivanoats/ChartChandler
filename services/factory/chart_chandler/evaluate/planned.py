"""A6 controls specific to a reviewed, open-intake MapSpec.

Derive the optimum from the request and the independently projected source,
never the planner, selected scale, or reported page count.
"""
import json
import re

from chart_chandler.contracts import canonical, digest, validate
from .atlas import PILOT_PINS, PRACTICE_PINS, PINS, registered, require
from .pipelines import palette

FRAMES = {"overview": [540, 342], "series": [342, 468]}


def binding(spec):
    raw = spec["restrictions"][-1]
    request = json.loads(raw)
    require(isinstance(request, dict) and raw == canonical(request).decode() and request.get("version") == "planned-1"
            and set(request) == {"version", "answers", "answers_sha256", "proposal_sha256", "family",
                                  "scale", "page_count", "frame_pt", "label_pt", "hatch"}
            and re.fullmatch(r"[0-9a-f]{64}", request["proposal_sha256"]), "Invalid proposal binding")
    answers = validate("intake/requirements", request["answers"])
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
            and request["scale"] in {20000, 25000, 30000, 40000}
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
    return request


def expected_layout(request, route):
    answers = request["answers"]
    x0, y0, x1, y1 = route.bounds
    options = []
    for family, (w, h) in FRAMES.items():
        if answers.get("layout", "auto") not in ("auto", family):
            continue
        for scale in (20000, 25000, 30000, 40000):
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
    require(abs(lines.length - length) <= .25 and (not length or
            GeometryCollection(wanted).hausdorff_distance(lines) < .025),
            "Wrong or missing woodland hatching")
