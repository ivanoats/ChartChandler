"""Private task-level holdouts. Only requirements may enter the map factory."""
from collections import Counter
from hashlib import sha256
import json

from pyproj import Transformer
from shapely.geometry import LineString, Point

from ..contracts import ROOT, validate
from .atlas import PINS, require
from .planned import expected_layout

# Freeze the entire A6 roster, including the private keys and distractors.
ROSTER_SHA256 = "02d4e0ba955c0ccb17c70ad4245f0ba82915d222fa04997909f2525df4c4f964"


def _source(slug):
    uri = f"fixtures/{slug}.geojson"
    require(uri in PINS, "Unregistered pilot geography")
    raw = (ROOT / uri).read_bytes()
    require(sha256(raw).hexdigest() == PINS[uri], "Pilot geography changed")
    project = Transformer.from_crs(4326, 32626, always_xy=True).transform
    stops = {}
    lines = {"road": [], "stream": [], "route": []}
    for feature in json.loads(raw)["features"]:
        properties = feature["properties"]
        kind, coordinates = properties["kind"], feature["geometry"]["coordinates"]
        if kind == "stop":
            stops[properties["name"]] = Point(project(*coordinates))
        elif kind in lines:
            lines[kind].append(LineString([project(*point) for point in coordinates]))
    route, = lines["route"]
    require(all(route.distance(stop) < 1 for stop in stops.values()), "Stop detached from route")
    return stops, route, lines


def _task(item, stops, route, lines):
    """Recompute the answer in projected metres without reading any rendered map."""
    choices = item["choices"]
    family = item["family"]
    if family == "sequence":
        start, end, steps = item["from"], item["toward"], item["steps"]
        names = sorted(stops, key=lambda name: route.project(stops[name]))
        if names.index(start) > names.index(end):
            names.reverse()
        path = names[names.index(start) + 1:names.index(end) + 1]
        require(type(steps) is int and 1 <= steps <= 2 and steps <= len(path), "Invalid stop count")
        ordinal = ("first", "second")[steps - 1]
        question = f"From {start} toward {end}, which is the {ordinal} named stop after {start}?"
        return question, path[steps-1], "Stop order from " + start + " → " + " → ".join(path[:steps]) + "."

    if family == "distance":
        start, end = item["from"], item["to"]
        distance = stops[start].distance(stops[end])
        errors = sorted((abs(int(label.removesuffix(" m")) - distance), label) for label in choices)
        require(all(label.endswith(" m") for label in choices) and errors[0][0] < 50 and errors[1][0] > 300,
                "Ambiguous distance options")
        question = f"Using the scale bar, which estimate is closest to the straight-line distance from {start} to {end}?"
        return question, errors[0][1], f"The stop centres are {distance:,.0f} m apart in the map projection."

    if family == "orientation":
        direction = item["direction"]
        require(direction in {"north", "south"}, "Invalid grid direction")
        ranked = sorted((stops[name].y, name) for name in choices)
        if direction == "north":
            ranked.reverse()
        question = f"Which of these stop symbols lies farthest {direction} on the map?"
        gap = abs(ranked[0][0] - ranked[1][0])
        reason = f"{ranked[0][1]} is {gap:.0f} m {direction} of {ranked[1][1]}, the next closest in that direction."
    else:
        kind = item["kind"]
        require(family == "proximity" and kind in {"road", "stream"}, "Invalid comparison feature")
        ranked = sorted((min(stops[name].distance(g) for g in lines[kind]), name) for name in choices)
        question = f"Which of these stop symbols is closest to a {kind} line? Use the legend to identify the line."
        gap = ranked[1][0] - ranked[0][0]
        reason = (f"{ranked[0][1]} is {ranked[0][0]:.0f} m from a {kind} line. "
                  f"The next closest option is {ranked[1][1]} at {ranked[1][0]:.0f} m.")
    require(gap * 1000 / item["scale"] >= 5, "Less than 5 mm of separation between the leading options")
    return question, ranked[0][1], reason


def _check(items):
    require([item["id"] for item in items] == [f"p{i:02}" for i in range(1, 13)], "Invalid pilot roster")
    require(Counter(item["family"] for item in items) == dict.fromkeys(
        ("sequence", "orientation", "distance", "proximity"), 3), "Unbalanced pilot purposes")
    sources = {slug: _source(slug) for slug in ("juniper-wash", "copper-vale")}
    result = []
    for item in items:
        require(item["source"] in sources, "Unknown geography")
        stops, route, lines = sources[item["source"]]
        requirements = dict(medium="print", geography={"source": item["source"]}, page_budget=item["pages"],
                            purpose=item["purpose"], audience=item["audience"], needs=["paper", *item["needs"]])
        validate("intake/requirements", requirements)
        expected_layout(dict(answers=requirements, family="overview" if item["pages"] == 1 else "series",
                             page_count=item["pages"], scale=item["scale"]), route)
        choices = item["choices"]
        require(isinstance(choices, list) and len(choices) == len(set(choices)) == 4, "Invalid pilot choices")
        if item["family"] != "distance":
            require(set(choices) <= stops.keys(), "Unknown stop in pilot choices")
        question, answer, reason = _task(item, stops, route, lines)
        correct = item["correct"]
        require(type(correct) is int and 0 <= correct < 4 and choices[correct] == answer, "Wrong pilot key")
        result.append(dict(id=item["id"], family=item["family"], requirements=requirements,
                           scale=item["scale"], choices=choices, correct=correct,
                           question=question, rationale=reason))
    require(len({row["requirements"]["purpose"] for row in result}) == 12, "Repeated brief")
    require(len({(row["question"], frozenset(row["choices"])) for row in result}) == 12, "Repeated task")
    return result


def cases():
    """Fresh evaluator-only records, with a checked zero-based correct choice."""
    raw = (ROOT / "fixtures/oracles/s13.json").read_bytes()
    require(sha256(raw).hexdigest() == ROSTER_SHA256, "Changed S13 holdouts")
    return _check(json.loads(raw))
