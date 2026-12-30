"""A6. Reconstruct each atlas sheet from pinned geography and inspect delivered marks."""
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import re
import subprocess

from PIL import Image
from . import pdf
from pyproj import Transformer
from shapely.affinity import affine_transform
from shapely.geometry import GeometryCollection, MultiLineString, Point, box, shape
from shapely.ops import transform

from chart_chandler.contracts import ROOT, digest as canonical_hash, validate
from chart_chandler.evaluate import digest, local, paper

# Independently pinned before examining renderer output. Read approved inputs only.
PINS = {
    "fixtures/copper-vale.geojson": "28dac7e59e98efc70f7c4adf26556a85ed6d453382e396a1237dbe15ad59a961",
    "fixtures/juniper-wash.geojson": "6b3b6a722efb77b067c989e640f795c02d7d3f0e6a2a2dc652816f652ab9f5cc",
}
WIDTH, HEIGHT = 342, 468
FRAME = (0, 0, WIDTH, HEIGHT)
# A6 geometry expectations. Never derive scale, family or profile from a delivered map.
TRIALS = {
    "copper-vale-crossings": ("series", 20000, 2, "atlas-survey-v1"),
    "copper-vale-woodland": ("overview", 25000, 1, "atlas-heath-v1"),
    "copper-vale-reproduction": ("series", 25000, 2, "atlas-ink-v1"),
    "juniper-wash-crossings": ("series", 30000, 2, "atlas-survey-v1"),
    "juniper-wash-woodland": ("series", 20000, 3, "atlas-heath-v1"),
    "juniper-wash-reproduction": ("overview", 40000, 1, "atlas-ink-v1"),
}


def trial(spec):
    identifier = spec.get("id", "")
    if not identifier.startswith("trial-"):
        return None
    from .registry import _palette

    case, _, medium = identifier[6:].rpartition("-")
    require(case in TRIALS and spec["medium"] == medium and medium in {"print", "web"},
            "Unregistered atlas brief or medium")
    family, scale, count, profile = TRIALS[case]
    uri = "fixtures/" + case.rsplit("-", 1)[0] + ".geojson"
    item, = spec["sources"]
    require(item["uri"] == uri and item["sha256"] == PINS[uri]
            and spec["style"]["profile_id"] == profile and spec["style"]["palette"] == _palette(profile),
            "Incorrect source or treatment for brief")
    if medium == "print":
        settings = spec["print"]
        expected = (9, 7.25) if family == "overview" else (6, 9)
        require((settings["trim_width_in"], settings["trim_height_in"]) == expected
                and settings["bleed_in"] == .125 and settings["dpi"] == 300
                and settings["binding_safe_in"] == .75 and settings["other_safe_in"] == .375
                and settings["binding_side"] == "left", "Incorrect print settings")
    return family, scale, count


def dimensions(spec):
    if spec.get("id", "").startswith("planned-"):
        from .planned import binding
        return tuple(binding(spec)["frame_pt"])
    plan = trial(spec)
    return (540, 342) if plan and plan[0] == "overview" else (WIDTH, HEIGHT)


class PlacementDefect(ValueError):
    """Measured collision or clipping in an otherwise readable map."""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(folder, name):
    return json.loads(local(folder, name).read_bytes())


def provenance(spec, art, source):
    item, = spec["sources"]
    uri = item["uri"]
    require(uri in PINS and spec["synthetic"] and item["id"] == "synthetic"
            and item["license"] == "Synthetic test data, permitted for project testing"
            and item["approval"] == "approved" and item["snapshot"] == "atlas-v1"
            and all(layer["source_id"] == item["id"] for layer in spec["layers"]), "Unapproved source")
    manifest = validate("source-manifest", read(source, "sources.json"))
    require(manifest["source"] == item and read(art, "run.json")["source_sha256"] == canonical_hash(manifest),
            "Source manifest differs")
    original = local(ROOT / "fixtures", Path(uri).name)
    require(PINS[uri] == digest(original) == item["sha256"] == digest(local(source, "snapshot.json"))
            == digest(local(art, "data.geojson")), "Unexpected source or changed editable data")
    features = json.loads(original.read_bytes())["features"]
    require(manifest["features"] == sorted(f["id"] for f in features), "Source feature inventory differs")
    if spec["medium"] == "print":
        with pdf.open(local(art, "atlas.pdf")) as doc:
            require(all("synthetic test data" in " ".join(page.get_text().lower().split()) for page in doc), "Missing print credit")
    else:
        require("synthetic test data" in local(art, "index.html").read_text().lower(), "Missing web credit")
    return f"{uri} · {PINS[uri]}"


def delivery(spec, art):
    run = validate("run-manifest", read(art, "run.json"))
    require(run["spec_sha256"] == canonical_hash(spec), "Changed specification")
    names = {"data.geojson", "atlas.json"}
    if spec["medium"] == "print":
        names.add("atlas.pdf")
        names.update(f"page-{i:02}.png" for i, _ in enumerate(read(art, "atlas.json")["pages"], 1))
    else:
        names.add("index.html")
    actual = {p.name: digest(local(art, p.name)) for p in art.iterdir() if p.name != "run.json"}
    require(names <= actual.keys() and actual == run["sha256"], "Missing artifact or changed digest")
    return f"{len(actual)} artifact hashes verified"


def controls(spec, art, source):
    """Transform original WGS84 vertices independently. Match the declared frames to every stop."""
    manifest = read(source, "sources.json")
    geo = spec["geography"]
    atlas = read(art, "atlas.json")
    require(geo["crs"] == manifest["crs"] == "EPSG:4326" and geo["extent"] == manifest["extent"]
            and 0 < geo["tolerance_m"] <= 1 and atlas["crs"] == "EPSG:32626", "Incorrect CRS or tolerance")
    uri = spec["sources"][0]["uri"]
    require(uri in PINS, "No independent atlas controls")
    features = read(ROOT / "fixtures", Path(uri).name)["features"]
    require(list(GeometryCollection([shape(f["geometry"]) for f in features]).bounds) == geo["extent"],
            "Extent differs from fixture bounds")
    require(sorted(l["id"] for l in spec["layers"] if l["required"]) == sorted(f["id"] for f in features),
            "Layer inventory differs from control")
    projected = {f["id"]: f for f in atlas["features"]}
    require(len(projected) == len(atlas["features"]) == len(features), "Projected inventory changed")
    convert = Transformer.from_crs(4326, 32626, always_xy=True)
    geometries, stops = {}, {}
    for feature in features:
        key, props = feature["id"], feature["properties"]
        observed = projected[key]
        require(all(observed[k] == props[k] for k in ("name", "kind")), f"Changed meaning for {key}")
        geometry = shape(feature["geometry"])
        require(box(*geo["extent"]).covers(geometry), f"Extent excludes {key}")
        geom = transform(convert.transform, geometry)
        geometries[key] = (props["kind"], geom)
        expected_coords = geom.exterior.coords if geom.geom_type == "Polygon" else geom.coords
        coords = observed["coordinates"]
        if props["kind"] == "stop":
            stops[key] = props["name"]
            coords = [coords]
        for a, b in zip(expected_coords, coords, strict=True):
            require(math.dist(a, b) <= geo["tolerance_m"], f"Changed coordinates for {key}")
    pages = atlas["pages"]
    brief = trial(spec)
    request = None
    if spec.get("id", "").startswith("planned-"):
        from .planned import binding, expected_layout
        request = binding(spec)
        require(canonical_hash(request) == canonical_hash(atlas.get("proposal")), "Wrong proposal for this render")
        brief = expected_layout(request, geometries["route"][1])
    else:
        require("proposal" not in atlas, "Unexpected proposal")
    width, height = dimensions(spec)
    if brief:
        family, denominator, count = brief
        require(atlas.get("family") == family and all(p.get("frame_pt") == [width, height] for p in pages),
                "Wrong family or frame for brief")
    else:
        denominator = 20000
        count = {"fixtures/copper-vale.geojson": 2, "fixtures/juniper-wash.geojson": 3}[uri]
        require("family" not in atlas and all("frame_pt" not in p for p in pages), "Unexpected trial geometry")
    require(len(pages) == count and all(p["scale"] == denominator for p in pages),
            "Incorrect benchmark sheet count or scale")
    sheets, labeled = [], set()
    for number, page in enumerate(pages, 1):
        x0, y0, x1, y1 = page["extent"]
        unit = 72 / (.0254 * page["scale"])
        require(abs((x1-x0)*unit-width) < .01 and abs((y1-y0)*unit-height) < .01, "Inconsistent sheet scale")
        if number > 1:
            previous = pages[number-2]
            require(page["scale"] == previous["scale"] and abs(y0-previous["extent"][1]) < .01
                    and abs(previous["extent"][2]-x0-.2*(x1-x0)) < .01, "Unexpected sheet overlap")
        frame = box(x0, y0, x1, y1)
        objects = {}
        for key, (kind, geom) in geometries.items():
            clipped = geom.intersection(frame)
            if not clipped.is_empty:
                objects[key] = (kind, affine_transform(clipped, (unit, 0, 0, -unit, -x0*unit, y1*unit)))
        required = {key: (stops[key], (g.x, g.y)) for key, (kind, g) in objects.items() if kind == "stop"
                    and .08*width <= g.x <= .92*width and .08*height <= g.y <= .92*height}
        require(Counter(page["stops"]) == Counter(required.keys()), f"Wrong stops on sheet {number}")
        labeled.update(required)
        sheets.append(dict(stops=required, objects=objects, unit=unit, scale=page["scale"], frame=(0, 0, width, height)))
        if request:
            sheets[-1].update(request=request, phase=((y1-x0)*unit) % 8)
    require(labeled == set(stops), "Incomplete stop coverage")
    whole = box(pages[0]["extent"][0], pages[0]["extent"][1], *pages[-1]["extent"][2:])
    route = geometries["route"][1]
    require(whole.covers(route) and whole.centroid.distance(route.envelope.centroid) <= .01,
            "Unexpected position or incomplete route coverage")
    return sheets


def label_check(sheets, frame=FRAME):
    """Only confirmed collisions or clipping qualify for automatic placement repair."""
    count = 0
    problems = []
    for sheet in sheets:
        page = sheet["page"]
        boxes = []
        for label in sheet["labels"]:
            rect = pdf.Rect(label["box"])
            name = label["name"]
            require(rect.is_valid and not rect.is_empty, f"Unmeasurable label {name}")
            if rect not in pdf.Rect(frame):
                problems.append(f"Page {page}: {name} clipped by frame")
            for symbol in sheet["symbols"]:
                if rect.intersects(pdf.Rect(symbol["box"])):
                    problems.append(f"Page {page}: {name} overlaps stop symbol")
            boxes.append((name, rect))
            count += 1
        for (a, rect), (b, other) in combinations(boxes, 2):
            if rect.intersects(other):
                problems.append(f"Page {page}: {a} / {b} overlap")
    if problems:
        raise PlacementDefect(" | ".join(dict.fromkeys(problems)))
    return f"{count} label bounds clear of frame, symbols and other labels"


def check_marks(sheets, controls, palette):
    for sheet in sheets:
        n = sheet["page"]
        check = controls[n-1]
        required = check["stops"]
        if "request" in check:
            from .planned import treatment
            treatment(sheet, check, palette)
        require(math.dist(sheet["frame"], check.get("frame", FRAME)) <= .05, f"Sheet {n} distorted map frame")
        require(Counter(a["name"] for a in sheet["labels"]) == Counter(s[0] for s in required.values()),
                f"Sheet {n} missing or unexpected name")
        require(len(sheet["symbols"]) == len(required), f"Sheet {n} missing stop")
        for key, (name, xy) in required.items():
            label, = [l for l in sheet["labels"] if l["name"] == name]
            rect = pdf.Rect(label["box"])
            require(rect.is_valid and not rect.is_empty and rect.height >= 8, f"Unmeasurable label {name}")
            require(label.get("id", key) == key and Point(xy).distance(box(*label["box"])) <= 100,
                    f"Detached {key}")
            if "buttons" in sheet:
                require(any(name in text for text in sheet["buttons"]), f"Missing selector for {name}")
            centres = [((x0+x1)/2, (y0+y1)/2) for s in sheet["symbols"]
                       if s.get("id", key) == key for x0, y0, x1, y1 in [s["box"]]
                       if abs(x1-x0-8) < .1 and abs(y1-y0-8) < .1]
            require(any(math.dist(c, xy) <= .10 for c in centres), f"Sheet {n} misplaced {name}")
        # Compare each visible class against the clipped, projected control geometries.
        for kind in ("route", "road", "contour", "stream", "woodland", "water"):
            expected = [g.boundary if "Polygon" in g.geom_type else g
                        for k, g in check["objects"].values() if k == kind]
            observed = sheet["layers"].get(kind, [])
            if "colors" in sheet:
                rgb = "rgb(" + ", ".join(map(str, bytes.fromhex(palette[kind][1:]))) + ")"
                require(all(c == rgb for c in sheet["colors"][kind]), f"Changed {kind} color")
            if not expected and not observed:
                continue
            require(observed and expected, f"Sheet {n} missing or unexpected {kind}")
            lines = MultiLineString(observed)
            control = MultiLineString([part for geom in expected for part in getattr(geom, "geoms", [geom])])
            require(control.hausdorff_distance(lines) <= .10 and abs(control.length-lines.length) <= .5,
                    f"Sheet {n} {kind} positions or lengths differ from projected source")
    observed = f"{len(sheets)} frames checked against clipped source features and stop anchors"
    if controls and "request" in controls[0]:
        request = controls[0]["request"]
        unit = "SVG units" if "buttons" in sheets[0] else "pt"
        observed += (f". Verified {request['label_pt']} {unit} labels, "
                     f"{'hatched' if request['hatch'] else 'solid'} woodland, "
                     f"{request['family']} at reference 1:{request['scale']:,}, "
                     f"{request['page_count']} of {request['answers']['page_budget']} sheets.")
    return observed


def print_sheets(art, spec, count):
    bottom = 92 + dimensions(spec)[1]
    colors = spec["style"]["palette"]
    kinds = {"route": 2.5, "road": 1.5, "stream": 1.1, "contour": .4}
    sheets = []

    def matches(kind, color):
        return color and math.dist(color, [n / 255 for n in bytes.fromhex(colors[kind][1:])]) < .001

    with pdf.open(local(art, "atlas.pdf")) as doc:
        require(len(doc) == count, "Wrong PDF page count")
        for n, page in enumerate(doc, 1):
            left = 63 if n % 2 else 36

            def offset(rect):
                x, y, a, b = rect
                return (x-left, y-92, a-left, b-92)

            sheet = dict(page=n, frame=(), labels=[], symbols=[], layers={}, bars=[], words=[], text=[])
            sheet.update(hatches=[], hatched_key=False)
            for span in (s for block in page.get_text("dict", flags=pdf.TEXT_PRESERVE_SPANS)["blocks"]
                         for line in block["lines"] for s in line["spans"]):
                name = " ".join(span["text"].split())
                if name and span.get("alpha", 255) and not span.get("char_flags",0) & 32:
                    sheet["text"].append(name)
                    if 92 < span["origin"][1] < bottom:
                        sheet["labels"].append(dict(name=name, box=offset(span["bbox"]), size=span["size"],
                                                    color=span["color"]))
                    else:
                        sheet["words"].append(span["bbox"])
            for d in page.get_drawings():
                r = d["rect"]
                items = d["items"]
                if abs(r.y0-(bottom+21)) < .1 and r.y0 == r.y1 and d["stroke_opacity"]:
                    sheet["bars"].append(r.width)
                if (items[0][0] == "l" and d["stroke_opacity"] and abs(d["width"]-.35) < .01
                        and matches("stream", d["color"])):
                    if bottom + 37.99 <= r.y0 <= r.y1 <= bottom + 47.01:
                        sheet["hatched_key"] = True
                    else:
                        sheet["hatches"].append([(p.x-left, p.y-92) for p in items[0][1:]])
                if r.y0 < 91.99 or r.y1 > bottom+.01:
                    continue
                if items[0][0] == "re" and d["stroke_opacity"] and r.width > 300:
                    sheet["frame"] = offset(r)
                if items[0][0] == "c" and d["fill_opacity"] and matches("ink", d["fill"]):
                    sheet["symbols"].append(dict(box=offset(r)))
                if items[0][0] != "l":
                    continue
                coords = [(p.x-left, p.y-92) for p in [items[0][1], *(item[2] for item in items)]]
                if d["stroke_opacity"]:
                    for kind, width in kinds.items():
                        if abs(d["width"]-width) < .01 and matches(kind, d["color"]):
                            sheet["layers"].setdefault(kind, []).append(coords)
                if d["fill_opacity"]:
                    for kind in ("woodland", "water"):
                        if matches(kind, d["fill"]):
                            sheet["layers"].setdefault(kind, []).append(coords+[coords[0]])
            sheets.append(sheet)
    return sheets


def boxes(art, spec=None):
    overview = dimensions(spec or {}) == (540, 342)
    w, h = (666, 540) if overview else (450, 666)
    with pdf.open(local(art, "atlas.pdf")) as doc:
        for p in doc:
            require(not p.rotation and all(math.dist(tuple(r), (0, 0, w, h)) < .5
                    for r in (p.mediabox, p.cropbox, p.bleedbox, p.rect))
                    and math.dist(tuple(p.trimbox), (9, 9, w-9, h-9)) < .5, "Incorrect trim, bleed or media")
    return "9 × 7.25 inch trim with ⅛ inch bleed" if overview else "All 6 × 9 inch trims with ⅛ inch bleed"


def rasters(art, settings):
    with pdf.open(local(art, "atlas.pdf")) as doc:
        for n, page in enumerate(doc, 1):
            path = local(art, f"page-{n:02}.png")
            paper.raster(path, settings)
            with Image.open(path) as im:
                require(im.convert("RGB").tobytes() == page.get_pixmap(dpi=settings["dpi"]).samples,
                        f"Page {n} PNG differs from the PDF")
    return "All page rasters match the PDF at approved DPI"


def layout(spec, art, count):
    sheets = print_sheets(art, spec, count)
    width, height = dimensions(spec)
    for sheet in sheets:
        left = 63 if sheet["page"] % 2 else 36
        safe = pdf.Rect(left-.5, 35.5, left+width+9.5, height+162.5)
        require(spec["title"] in sheet["text"] and all(pdf.Rect(r) in safe for r in sheet["words"]),
                f"Sheet {sheet['page']} missing title or unsafe text")
    return sheets


def scale(sheets, controls, browser):
    if browser is not None:
        require(len(browser["bars"]) == 4, "Missing scale measures")
        for bar in browser["bars"]:
            require(bar["unit"] > 0 and re.fullmatch(r"\d+ m", bar["label"]), "Wrong web scale units")
            length = bar["length"] / bar["unit"] / controls[0]["unit"]
            require(abs(length-int(bar["label"].split()[0])) < 1, "Incorrect web bar length")
        return "Mobile and desktop bars before and after zoom"
    for sheet, control in zip(sheets, controls, strict=True):
        require(f"1:{control['scale']:,}" in sheet["text"], "Incorrect denominator")
        claim, = [int(t.split()[0]) for t in sheet["text"] if re.fullmatch(r"\d+ m", t)]
        length, = sheet["bars"]
        require(abs(length/control["unit"]-claim) <= 1, "Incorrect printed bar length")
    return f"1:{controls[0]['scale']:,} and all printed bars agree"


def web_sheets(spec, art, count):
    try:
        result = subprocess.run(["node", str(ROOT / "tests/acceptance/atlas.mjs"),
                                 str(local(art, "index.html")), str(count), str(dimensions(spec)[0])],
                                timeout=35, capture_output=True, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Chromium probe unavailable") from error
    browser = json.loads(result.stdout)
    require(not browser.get("error"), browser.get("error"))
    require(browser["title"] == spec["title"], "Incorrect web title")
    sheets = browser["sheets"]
    require(len(sheets) == count*2, "Incomplete sheet coverage")
    return sheets, browser


def inspect_atlas(spec, artifacts: Path, source: Path):
    """Only placement defects are repairable. Never promote incomplete evidence."""
    checks = []

    def probe(key, expected, evidence, fn=None, tolerance="exact"):
        observation, verdict = "Independent evidence pending", "unverified"
        value = None
        if fn:
            try:
                value = fn()
                observation = value if isinstance(value, str) else expected
                verdict = "pass"
            except Exception as error:
                observation = str(error)[:480] or type(error).__name__
                if key != "LBL-01" or isinstance(error, PlacementDefect):
                    verdict = "fail"
        checks.append(dict(id=key, severity="blocking", expected=expected, evidence=evidence,
                           tolerance=tolerance, observation=observation, verdict=verdict))
        return value

    printed = spec["medium"] == "print"
    evidence = "atlas.pdf" if printed else "tests/acceptance/atlas.mjs"
    active = probe("SRC-01", "Approved, credited and unchanged source", "snapshot.json and data.geojson",
                   lambda: provenance(spec, artifacts, source))
    intact = probe("DEL-01", "Manifest and artifact inventory match", "run.json",
                   lambda: delivery(spec, artifacts))
    plan = probe("GEO-01", "Source features, CRS, stop selection and overlapping frames verified",
                 "Original WGS84 snapshot and atlas.json", lambda: controls(spec, artifacts, source), "1 m")
    available = active and intact and plan
    browser = None
    if printed:
        probe("PRT-01", "Approved trim and bleed", evidence, lambda: boxes(artifacts, spec), "0.5 pt")
        probe("PRT-02", "Raster resolution and PDF parity", "page PNGs",
              lambda: rasters(artifacts, spec["print"]))
        sheets = probe("PRT-03", "Safe margins with alternating binding", evidence,
                       (lambda: layout(spec, artifacts, len(plan))) if available else None)
    else:
        result = probe("WEB-01", "Offline credit, keyboard zoom and pan, reset and controls", evidence,
                       (lambda: web_sheets(spec, artifacts, len(plan))) if available else None)
        sheets, browser = result if result else (None, None)
    if sheets:
        marks = probe("GEO-02", "All projected marks and labels in each frame", evidence,
                      lambda: check_marks(sheets, plan, spec["style"]["palette"]), "0.10 pt marks")
        probe("GEO-04", "Scale from visible bars", evidence, lambda: scale(sheets, plan, browser), "1 m")
        if marks:
            probe("LBL-01", "No overlaps or clipping", evidence, lambda: label_check(sheets, plan[0]["frame"]), "measured bounds")
    probe("VIS-01", "Owner rubric review", "tests/acceptance/review.md")
    probe("RUN-01", "Repetition and recovery", "Separate comparison required")
    for key in sorted(set(spec["acceptance_checks"]) - {c["id"] for c in checks}):
        probe(key, "Evidence required", "Unavailable observations")
    return validate("qa-report", dict(version="0.1", accepted=False, checks=checks))
