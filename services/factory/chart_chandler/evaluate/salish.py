"""Independent Census controls, decoded print marks and real-browser observations."""
import base64
from functools import cache
from io import BytesIO
from itertools import combinations
import json
from math import dist
from pathlib import Path
import subprocess

from PIL import Image
from pyproj import Transformer
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box, shape
from shapely import hausdorff_distance, transform

from ..contracts import BASE_CHECKS, EXTRA_CHECKS, ROOT, require_web_workspace, validate
from ..contracts import digest as canonical_hash
from . import digest, local, pdf

ORACLE = "23fc4ca2b785beaadcdc4e8ea22cc2be932e5d058e003ac0b77643a069b2b7ef"
DATA = "7c786afea2b551a27b908e9c5a27a10a245c9c4b2b63b2010c6cac11bc2b328f"
PROVENANCE = "a1e6c2ff71d092fbc22e7567275265cdb931a3ee44e09330d665063320bfc987"
FILES = {"print": {"atlas.pdf", "page-01.png"}, "web": {"index.html"}}
FRAME = box(0, 0, 720, 432)
METRES_PT = 75000 * .0254 / 72
ROUTE = (173, 59, 36)
INK = (23, 63, 72)
DEPARTURE = (18, 89, 145)
LEGEND = "Orcas to Friday Harbor · direct departure west (schematic)"


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _pinned(folder, name, pin):
    path = local(folder, name)
    _check(digest(path) == pin, f"Changed {name}")
    return json.loads(path.read_bytes())


def _manifest(directory, medium):
    manifest = validate("run-manifest", json.loads(local(directory, "run.json").read_bytes()))
    names = FILES[medium]
    _check({p.name for p in directory.iterdir()} == names | {"run.json"}, "Unexpected package contents")
    expected = {name: digest(local(directory, name)) for name in names}
    _check(manifest["sha256"] == expected, "Mismatched artifact digests")
    return manifest


def verify_pair(primary: Path, repeat: Path, medium: str) -> bool:
    """Compare clean repeats including manifests. This alone cannot prove crash recovery."""
    try:
        return (not primary.samefile(repeat)
                and _manifest(primary, medium) == _manifest(repeat, medium)
                and digest(primary / "run.json") == digest(repeat / "run.json"))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _package(spec, artifacts, source):
    run = _manifest(artifacts, spec["medium"])
    _check(run["spec_sha256"] == canonical_hash(spec), "Wrong MapSpec binding")
    _check(run["source_sha256"] == canonical_hash(json.loads(local(source, "sources.json").read_bytes())),
           "Wrong sources binding")
    return "All artifacts, specification and source manifest match"


def _ink(image):
    # Require visible dark text within the measured bounds, even if a PDF
    # text operator or a DOM node is present under an opaque overlay.
    return sum(image.convert("L").histogram()[:150]) > .02 * image.width * image.height


def _credit(spec, source, controls, views):
    provenance = _pinned(source, "provenance.json", PROVENANCE)
    _pinned(source, "snapshot.json", DATA)
    descriptor, = spec["sources"]
    _check(spec["synthetic"] is False and descriptor["id"] == "tiger"
           and descriptor["license"] == provenance["license"]
           and descriptor["uri"] == "fixtures/public/san-juan.geojson"
           and descriptor["snapshot"] == "TIGER/Line 2025"
           and descriptor["sha256"] == provenance["data_sha256"] == DATA
           and descriptor["approval"] == "approved"
           and all(layer["source_id"] == "tiger" for layer in spec["layers"]), "Wrong source or rights")
    _check(json.loads(local(source, "sources.json").read_bytes()) ==
           dict(version="salish-1", source=descriptor, provenance_sha256=PROVENANCE), "Source manifest changed")
    edges, water = provenance["archives"]
    _check(edges["sha256"] == controls["edges_sha256"] and water["sha256"] == controls["water_sha256"]
           and sorted(map(int, controls["crossings"])) == edges["selected_tlids"], "Wrong Census inputs")
    for view in views():
        text = " ".join(view["text"].split())
        for key in ("credit", "trademark", "warning"):
            _check(provenance[key] in text, f"Missing {key}")
            if "spans" in view:
                span, = [s for s in view["spans"] if s["text"] == provenance[key]]
                bounds = tuple(round(p * view["factor"]) for p in span["bbox"])
                visible = view["image"].crop(bounds)
            else:
                credit, = [c for c in view["credits"] if c["text"] == provenance[key]]
                visible = Image.open(BytesIO(base64.b64decode(credit["image"])))
            _check(_ink(visible), f"Obscured {key}")
    return f"Census 2025 credit, trademark, warning, review-only snapshot {DATA}"


def _routes(paths, controls):
    network = MultiLineString(paths)
    reference = MultiLineString(list(controls["crossings"].values()))
    _check(network.is_valid and abs(network.length - reference.length) <= .25
           and hausdorff_distance(reference, network, densify=.1) <= .05, "Wrong crossing network")


def _projected(source, controls):
    # Census stores NAD83. EPSG:1188 leaves the archived angular coordinates unchanged.
    projection = Transformer.from_crs(4269, 26910, always_xy=True)
    cx, cy = controls["center_m"]

    def project(x, y):
        east, north = projection.transform(x, y)
        return 360 + (east - cx) / METRES_PT, 216 - (north - cy) / METRES_PT

    features = json.loads(local(source, "snapshot.json").read_bytes())["features"]
    geometry = {f["id"]: transform(shape(f["geometry"]), project, interleaved=False) for f in features}
    _check(len(features) == len(geometry) == 6 and all(g.is_valid for g in geometry.values()), "Bad geometry")
    return geometry


def _geography(spec, geometry, controls):
    geo = spec["geography"]
    _check(geo["crs"] == "EPSG:4326" and geo["tolerance_m"] == 10 and
           geo["extent"] == [-123.076501818, 48.512551464, -122.815349863, 48.617325902],
           "Unexpected geographic frame")
    land = geometry["land"].intersection(FRAME)
    _check(abs(land.area - controls["land_area_pt2"]) < .5 and len(land.geoms) == 45, "Wrong coastline")
    for key, probes in controls["samples"].items():
        _check(all(land.covers(Point(pt)) == (key == "land") for pt in probes), f"Misplaced {key}")
    _routes([line.coords for line in geometry["crossing"].geoms], controls)
    for name, pt in controls["terminals"].items():
        _check(geometry[name.lower().replace(" ", "-")].distance(Point(pt)) < .001, f"Misplaced {name}")
    return "EPSG:26910, 45 land components, 29 Census edges and four endpoints"


def _rgb(color):
    return tuple(round(255 * c) for c in color or ())


def _print_view(artifacts, controls):
    with pdf.open(local(artifacts, "atlas.pdf")) as document:
        page, = document
        _check(page.mediabox == (0, 0, 810, 630), "Wrong page size")
        spans = page.marks.spans
        labels = [dict(name=s["text"], box=s["bbox"] + (-45, -90, -45, -90), size=s["size"])
                  for s in spans if s["text"] in controls["terminals"] and s["color"] != 0xFFFFFF]
        paths, dots, bars, shafts, heads = [], [], [], [], []
        for mark in page.get_drawings():
            rect = mark["rect"]
            stroke = _rgb(mark["color"])
            if stroke == INK and mark["stroke_opacity"] == 1 and mark["width"] == 2:
                if rect.height == 0 and not mark["dash"]:
                    bars.append(rect + (-45, -90, -45, -90))
            if not (45 <= rect.x0 and rect.x1 <= 765 and 90 <= rect.y0 and rect.y1 <= 522):
                continue
            if stroke == DEPARTURE or _rgb(mark["fill"]) == DEPARTURE:
                items = mark["items"]
                line = [items[0][1], *(item[2] for item in items)]
                coords = [(p.x - 45, p.y - 90) for p in line]
                if (stroke == DEPARTURE and mark["stroke_opacity"] == 1 and not mark["dash"]
                        and mark["width"] == 3):
                    shafts.append(coords)
                if _rgb(mark["fill"]) == DEPARTURE and mark["fill_opacity"] == 1:
                    heads.append(coords[:-1] if coords[-1] == coords[0] else coords)
            if stroke == ROUTE and mark["stroke_opacity"] == 1 and mark["width"] == 2.5:
                for op, start, end in mark["items"]:
                    _check(op == "l", "Expected straight crossing segments")
                    paths.append([(p.x - 45, p.y - 90) for p in (start, end)])
            if _rgb(mark["fill"]) == INK and mark["fill_opacity"] == 1 and abs(rect.width-10) < .05:
                dots.append(rect + (-45, -90, -45, -90))
        return dict(labels=labels, paths=paths, dots=dots, shafts=shafts, heads=heads,
                    bar=bars[0] if len(bars) == 1 else None, spans=spans,
                    text=" ".join(s["text"] for s in spans), height=432,
                    trim=page.trimbox, crop=page.cropbox, bleed=page.bleedbox,
                    image=page.get_pixmap(dpi=300).image, offset=(45, 90), factor=300/72)


def _web_views(artifacts):
    require_web_workspace()
    result = subprocess.run(["node", str(ROOT / "tests/acceptance/salish.mjs"),
                             str(local(artifacts, "index.html"))], timeout=35,
                            check=False, capture_output=True, text=True)
    _check(result.returncode == 0, "Offline Chromium interaction or inspection failed")
    views = json.loads(result.stdout)
    _check(len(views) == 2, "Expected desktop and mobile inspection")
    for view in views:
        image = Image.open(BytesIO(base64.b64decode(view["image"]))).convert("RGB")
        view.update(image=image, offset=(0, 0), factor=image.width/720)
    return views


def _pixel(view, pt):
    x, y = [int((p + offset)*view["factor"]) for p, offset in zip(pt, view["offset"], strict=True)]
    return view["image"].getpixel((x, y))


def _departure(view, controls, land):
    # The owner's directional annotation must never replace an archived edge.
    # Check the sign and visible head independently of the route beneath it.
    _check(len(view["shafts"]) == len(view["heads"]) == 1, "Missing or duplicate departure arrow")
    points = view["shafts"][0]
    tip, a, b = view["heads"][0]
    head, shaft = Polygon([tip, a, b]), LineString(points)
    origin = controls["terminals"]["Orcas"]
    _check(dist(origin, points[0]) < .05, "Departure detached from Orcas")
    _check(all(x1 <= x0 for (x0, _), (x1, _) in zip(points, points[1:]))
           and tip[0] < min(a[0], b[0]) - 3 and min(a[1], b[1]) < tip[1] < max(a[1], b[1])
           and head.area > 10 and head.distance(Point(points[-1])) < .05,
           "Departure must point west")
    corridor = LineString(controls["crossings"]["152179143"])
    _check(dist(tip, (327, 84)) < 5 and corridor.distance(Point(tip)) < 2,
           "Departure misses the western crossing corridor")
    outside_dot = shaft.buffer(1.5).difference(Point(origin).buffer(5))
    _check(land.disjoint(outside_dot) and land.disjoint(head), "Departure crosses land")
    probes = [shaft.interpolate(t, normalized=True) for t in (.25, .4, .55, .7)]
    probes.append(head.centroid)
    _check(all(dist(_pixel(view, (p.x, p.y)), DEPARTURE) <= 35 for p in probes), "Departure ink obscured")
    _check(LEGEND in " ".join(view["text"].split()), "Missing schematic departure legend")
    if "spans" in view:
        span, = [s for s in view["spans"] if s["text"] == LEGEND]
        bounds = tuple(round(p * view["factor"]) for p in span["bbox"])
        visible = view["image"].crop(bounds)
    else:
        _check(view["legend"], "Hidden schematic departure legend")
        visible = Image.open(BytesIO(base64.b64decode(view["legend"])))
    _check(_ink(visible), "Obscured schematic departure legend")


def _marks(views, controls, land):
    for view in views():
        _check(abs(view["height"]-432) < .1, "Wrong frame aspect ratio")
        _routes(view["paths"], controls)
        _departure(view, controls, land)
        _check(len(view["dots"]) == 4, "Expected four terminal markers")
        for name, pt in controls["terminals"].items():
            _check(any(dist(((x+r)/2, (y+b)/2), pt) < .05 and abs(r-x-10) < .05 and abs(b-y-10) < .05
                       for x, y, r, b in view["dots"]) and dist(_pixel(view, pt), INK) <= 8,
                   f"Missing marker at {name}")
        # Allow text, legend and antialiasing to obscure a minority of the interior samples.
        for key, rgb in (("land", (245, 240, 221)), ("sea", (214, 232, 234))):
            probes = controls["samples"][key]
            hits = sum(dist(_pixel(view, p), rgb) <= 8 for p in probes)
            _check(hits / len(probes) >= .90, f"{key} pixels match only {hits}/{len(probes)} controls")
        probes = [line.interpolate(.5, normalized=True).coords[0]
                  for line in MultiLineString(list(controls["crossings"].values())).geoms if line.length >= 16]
        _check(sum(dist(_pixel(view, p), ROUTE) <= 35 for p in probes) >= .8*len(probes),
               "Crossings obscured")
    return "Projected vectors, endpoints, route ink, westbound Orcas schematic and 770 interior land and sea probes checked"


def _labels(views, controls):
    terminals = controls["terminals"]
    for view in views():
        labels = view["labels"]
        _check(sorted(label["name"] for label in labels) == sorted(terminals), "Wrong terminal names")
        boxes = []
        for label in labels:
            rect = box(*label["box"])
            name = label["name"]
            distances = {k: rect.distance(Point(pt)) for k, pt in terminals.items()}
            _check(FRAME.covers(rect) and label["size"] >= 13.99 and rect.area > 0
                   and 6 <= distances[name] <= 24 and min(distances, key=distances.get) == name,
                   f"Invalid size, bounds or terminal association for {name}")
            bounds = tuple(round((p + off) * view["factor"])
                           for p, off in zip(label["box"], view["offset"] * 2, strict=True))
            _check(_ink(view["image"].crop(bounds)), f"Obscured terminal name {name}")
            boxes.append(rect)
        _check(all(a.disjoint(b) for a, b in combinations(boxes, 2)), "Overlapping labels")
    return "Four distinct, legible terminal names associated with their nearest marker"


def _scale(views, medium):
    for view in views():
        text = " ".join(view["text"].split()).lower()
        expected = "1:75,000" if medium == "print" else "variable scale"
        _check(all(term in text for term in ("2 km", expected, "san juan islands", "ferry crossing", "terminal")),
               "Missing scale, title or legend")
        _check(view["bar"] is not None, "No visible scale bar")
        left, y, right, bottom = view["bar"]
        _check(abs(right - left - 2000 / METRES_PT) < .05 and bottom == y, "Wrong 2 km scale bar length")
        _check(all(dist(_pixel(view, (left + (right-left)*i/8, y)), INK) < 35 for i in range(1, 8)),
               "Scale bar obscured")
    return "2 km measured against independently projected frame, legend and scale present"


def _boxes(view):
    _check(view["trim"] == (9, 9, 801, 621) and view["crop"] == view["bleed"] == (0, 0, 810, 630),
           "Incorrect page boxes")
    return "11 × 8.5 in plus 9 pt bleed"


def _pixels(artifacts, view):
    with Image.open(local(artifacts, "page-01.png")) as image:
        _check(image.format == "PNG" and image.size == (3375, 2625) and image.mode == "RGB"
               and dist(image.info["dpi"], (300, 300)) < .1
               and image.tobytes() == view["image"].tobytes(), "PNG differs from 300 dpi PDF")
    return "3375 × 2625 identical decoded pixels"


def _text(view):
    _check(view["spans"] and all(s["bbox"] in view["trim"] and s["size"] >= 8
                                 for s in view["spans"]), "Text too small or outside trim")
    return "All measured glyph bounds inside trim at 8 pt or larger"


def _interactions(views, controls):
    for view in views():
        for name in controls["terminals"]:
            selection = view["selections"][name.lower().replace(" ", "-")]
            island = "San Juan" if name == "Friday Harbor" else name
            _check(selection["label"] == name and selection["detail"] == f"{name} · {island} Island",
                   f"Wrong details for {name}")
            x, y = controls["terminals"][name]
            left, top, width, height = selection["view"]
            _check(0 < width < 720 and 0 < height < 432
                   and left < x < left + width and top < y < top + height, f"Offscreen selection for {name}")
    return "Desktop and mobile offline Chromium, keyboard zoom, pan, reset and four terminal selections"


def automated_pass(report, medium):
    """Reject omissions, duplicates and unsupported claims of human or recovery evidence."""
    validate("qa-report", report)
    required = BASE_CHECKS | EXTRA_CHECKS[medium] | {"LBL-01"}
    checks = report["checks"]
    return (not report["accepted"] and sorted(c["id"] for c in checks) == sorted(required)
            and all(c["severity"] == "blocking" and c["verdict"] ==
                    ("unverified" if c["id"] in {"VIS-01", "RUN-01"} else "pass") for c in checks))


def evaluate(spec, artifacts: Path, source: Path):
    controls = _pinned(ROOT / "fixtures/oracles", "salish.json", ORACLE)
    medium = spec["medium"]
    checks = []

    @cache
    def geometry():
        return _projected(source, controls)

    @cache
    def views():
        try:
            return [_print_view(artifacts, controls)] if medium == "print" else _web_views(artifacts)
        except Exception as exc:
            # Do not relaunch a failing browser for every dependent assertion.
            return str(exc)[:256] or type(exc).__name__

    def observed():
        result = views()
        if isinstance(result, str):
            raise ValueError(result)
        return result

    def probe(key, expected, evidence, observe=None, tolerance="exact"):
        observation, verdict = "Independent evidence pending", "unverified"
        if observe:
            try:
                observation, verdict = observe(), "pass"
            except Exception as exc:
                observation, verdict = str(exc)[:256] or type(exc).__name__, "fail"
        checks.append(dict(id=key, severity="blocking", expected=expected, evidence=evidence,
                           tolerance=tolerance, observation=observation, verdict=verdict))

    artifact = "atlas.pdf" if medium == "print" else "index.html"
    probe("DEL-01", "Complete manifest and bindings", "run.json", lambda: _package(spec, artifacts, source))
    probe("SRC-01", "Pinned Census source and visible terms", f"provenance.json and {artifact}",
          lambda: _credit(spec, source, controls, observed))
    probe("GEO-01", "Projected Census geometry", "snapshot.json", lambda: _geography(spec, geometry(), controls),
          "0.05 pt network, 0.001 pt endpoints, 0.5 square pt land")
    probe("GEO-02", "Visible Census network, islands and westbound Orcas schematic", artifact,
          lambda: _marks(observed, controls, geometry()["land"]),
          "0.05 pt, 90% interior land and sea matches separately, 80% route probes")
    probe("GEO-04", "Measured 2 km scale", artifact, lambda: _scale(observed, medium), "0.05 pt")
    probe("LBL-01", "Unambiguous, nonoverlapping labels", artifact, lambda: _labels(observed, controls),
          "6–24 pt to nearest marker centre")
    if medium == "print":
        probe("PRT-01", "Trim, bleed and crop geometry", artifact, lambda: _boxes(observed()[0]))
        probe("PRT-02", "300 dpi pixel parity", "page-01.png", lambda: _pixels(artifacts, observed()[0]))
        probe("PRT-03", "Text bounds and size", artifact, lambda: _text(observed()[0]))
    else:
        probe("WEB-01", "Keyboard-accessible offline viewer", artifact, lambda: _interactions(observed, controls))
    probe("VIS-01", "Owner rubric review", "Human review required")
    probe("RUN-01", "Repeat and interrupted resume", "Separate repeat and recovery evidence required")
    return validate("qa-report", dict(version="0.1", accepted=False, checks=checks))
