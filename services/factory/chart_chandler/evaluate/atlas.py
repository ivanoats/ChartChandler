"""A6. Reconstruct each atlas sheet from pinned geography and inspect delivered marks."""
from collections import Counter
from itertools import combinations, pairwise
import json
import math
from pathlib import Path
import re
import subprocess
from typing import NamedTuple

from PIL import Image
from pypdf import PdfReader
from pyproj import Transformer
from shapely.affinity import affine_transform
from shapely.geometry import GeometryCollection, MultiLineString, Point, box, shape
from shapely.ops import transform

from ..contracts import ROOT, digest as canonical_hash, require_web_workspace, validate
from . import digest, local, paper, pdf


class Source(NamedTuple):
    group: str
    scale: int
    sheets: int
    sha256: str


# A6 pins come from the original fixtures. These are unplanned series defaults.
# Reviewed requests get their own independent layout calculation below.
SOURCES = {
    "reed-fen": Source("pilot", 20000, 2, "16a7601d72cf6b1689a82c1590bc0b7cefb42ddcf18a714a27b89ff820c7b1d1"),
    "basalt-cut": Source("pilot", 20000, 2, "d20c79c88c249b3e633898c9f7d9f6a4a82f65be92ae923e271934947db5fd48"),
    "willow-sound": Source("pilot", 20000, 2, "f9c0c534bcba773665c161f41a43d51b1174c3f2255a40d50efbbeb70d9fbf0b"),
    "mica-pass": Source("pilot", 20000, 2, "721d52142604788363698a2895bade3c539bb11ac62b3fbea2b6a89c3172aaea"),
    "tarn-bowl": Source("pilot", 20000, 2, "1ddb3c5337b21d52ebc51b3a4bfbbf02207aed36b61c13ad35154b493772350c"),
    "linden-park": Source("pilot", 20000, 2, "9c1b2b5366f6de1408035fc8f25fba19194b53c23621eb7dce714265ed0d544e"),
    "salt-marsh": Source("pilot", 20000, 3, "412ee68777bd5cd7b953d9133f57a84dff7f7a942c0e00e71de1c69fe3db43ed"),
    "granite-spur": Source("pilot", 20000, 3, "2040e256bc23c026201d8a84eb8287141f545d93add807de0436832805b81528"),
    "silver-braid": Source("pilot", 20000, 3, "394a8dd32db79623a334297e654c8a7f240bca4ae8cbe8256fee4b72e76caecb"),
    "cedar-bench": Source("pilot", 20000, 3, "7cdf60a975b20873df7e4f5bb1533363616b159a649748b74c313e99330ea1b0"),
    "frost-lakes": Source("pilot", 20000, 3, "0a6a04edd9d0c77678a31fe9a95bc860ea59ed433f2272f72e20bbbb6fb159f4"),
    "elm-hills": Source("pilot", 20000, 3, "a4d272e60c2f19c3b147c3c87d62a72f16811cba59e83365287fb51dc01fb553"),
    "fox-reach": Source("practice", 20000, 3, "0298d8728edcd8187e05b3d7c11b4908ff45b2f1fb71dc96d32b85aa262f1bb5"),
    "opal-glen": Source("practice", 20000, 2, "6069e7949683137b8e4e4ac131c54b700cf5d1079b32659798895ae6d41e77ce"),
    "pine-inlet": Source("practice", 20000, 2, "6eccf99410fe2dc6a2ffa26d70fc5036bf93c4453bddc3049155c0562e6c8988"),
    "birch-beck": Source("practice", 20000, 2, "e4720f967e3a6998e1d26cd61721fb153be22f8f9fed9e80f6f2667f30d7e0ba"),
    "alder-fork": Source("standard", 20000, 2, "8f7923cf0c2e49b708eeee809076d9bfe742a92764bd962e72c9bb4f851f1595"),
    "basalt-brook": Source("standard", 20000, 3, "066fc5b525ada619b854bb0d889b38bda76331f50eb928516abdc495612ec782"),
    "copper-vale": Source("standard", 20000, 2, "28dac7e59e98efc70f7c4adf26556a85ed6d453382e396a1237dbe15ad59a961"),
    "juniper-wash": Source("standard", 20000, 3, "6b3b6a722efb77b067c989e640f795c02d7d3f0e6a2a2dc652816f652ab9f5cc"),
}
PINS = {f"fixtures/{slug}.geojson": row.sha256 for slug, row in SOURCES.items()}
PILOT_PINS = {uri: pin for uri, pin in PINS.items() if SOURCES[Path(uri).stem].group == "pilot"}
PRACTICE_PINS = {uri: pin for uri, pin in PINS.items() if SOURCES[Path(uri).stem].group == "practice"}
CRS, PROJECTED_CRS = "EPSG:4326", "EPSG:32626"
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
    """Measured clipping, collision or ambiguous placement on an otherwise intact map."""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(folder, name):
    return json.loads(local(folder, name).read_bytes())


def registered(spec, uri):
    """The additional synthetic areas only support reviewed print proposals."""
    if uri in PILOT_PINS or uri in PRACTICE_PINS:
        return spec["id"].startswith("planned-") and spec["medium"] == "print"
    return uri in PINS


def provenance(spec, art, source):
    item, = spec["sources"]
    uri = item["uri"]
    require(registered(spec, uri) and spec["synthetic"] and item["id"] == "synthetic"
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
    if spec.get("id", "").startswith("planned-"):
        from .planned import binding
        from .print_stages import check_versions
        check_versions(binding(spec)["answers"], run["versions"])
    else:
        require("road_clearance" not in run["versions"], "Unrequested road clearance")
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
    require(geo["crs"] == manifest["crs"] == CRS and geo["extent"] == manifest["extent"]
            and 0 < geo["tolerance_m"] <= 1 and atlas["crs"] == PROJECTED_CRS, "Incorrect CRS or tolerance")
    uri = spec["sources"][0]["uri"]
    require(registered(spec, uri), "No independent atlas controls")
    features = read(ROOT / "fixtures", Path(uri).name)["features"]
    require(list(GeometryCollection([shape(f["geometry"]) for f in features]).bounds) == geo["extent"],
            "Extent differs from fixture bounds")
    require(sorted(l["id"] for l in spec["layers"] if l["required"]) == sorted(f["id"] for f in features),
            "Layer inventory differs from control")
    projected = {f["id"]: f for f in atlas["features"]}
    require(len(projected) == len(atlas["features"]) == len(features), "Projected inventory changed")
    convert = Transformer.from_crs(CRS, PROJECTED_CRS, always_xy=True)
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
        series = SOURCES[Path(uri).stem]
        denominator, count = series.scale, series.sheets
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
            if request["answers"].get("composition") and request["family"] == "overview":
                route = geometries["route"][1]
                order = sorted((route.project(geometries[key][1]), name) for key, name in stops.items())
                require(len(order) >= 2 and order[0][0] < order[1][0] and order[-2][0] < order[-1][0],
                        "Ambiguous trail endpoint")
                sheets[-1]["endpoints"] = order[0][1], order[-1][1]
            if request["answers"].get("symbols") == "diamond":
                sheets[-1]["contours"] = [
                    affine_transform(geom, (unit, 0, 0, -unit, -x0*unit, y1*unit))
                    for key, (kind, geom) in geometries.items() if key in objects and kind == "contour"]
            if request["answers"].get("edition") == "classic":
                sheets[-1]["full_route"] = affine_transform(
                    geometries["route"][1], (unit, 0, 0, -unit, -x0*unit, y1*unit))
            if request["answers"].get("edition") == "alpine":
                sheets[-1]["grid"] = ((-x0*unit) % 15, (y1*unit) % 15)
    require(labeled == set(stops), "Incomplete stop coverage")
    whole = box(pages[0]["extent"][0], pages[0]["extent"][1], *pages[-1]["extent"][2:])
    route = geometries["route"][1]
    require(whole.covers(route) and whole.centroid.distance(route.envelope.centroid) <= .01,
            "Unexpected position or incomplete route coverage")
    return sheets


def label_check(sheets, frame=FRAME, *, ambiguous=(), report_all=False):
    """Only confirmed placement defects qualify for automatic repair."""
    from .network_clearance import interleaved

    count = corners = 0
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
            boxes.append((label, rect))
            count += 1
        for (a, rect), (b, other) in combinations(boxes, 2):
            if rect.intersects(other):
                if sheet.get("road_clearance") == "5" and interleaved(sheet, a, b):
                    corners += 1
                    continue
                problems.append(f"Page {page}: {a['name']} / {b['name']} overlap")
    # Legacy reports show only the first failing group. For network requests
    # a collision must not hide a road or stream obstruction in the same proof.
    if report_all:
        problems.extend(ambiguous)
    if problems:
        raise PlacementDefect(" | ".join(dict.fromkeys(problems)))
    if ambiguous:
        raise PlacementDefect(" | ".join(dict.fromkeys(ambiguous)))
    if corners:
        return (f"{count} labels clear of frame, symbols and other labels. "
                f"Verified text and background clearance by row for {corners} interleaved pairs.")
    return f"{count} label bounds clear of frame, symbols and other labels"


def _attachments(sheet, centres):
    """Bind measured text boxes to measured symbols, independently of layout hints."""
    bounds = {label["name"]: box(*label["box"]) for label in sheet["labels"]}
    linked = set()
    for start, end in sheet.get("leaders", []):
        # Each leader runs from one registered dot to its own name. Its
        # backing extends beyond the measured text, by up to 6 pt at 14 pt.
        anchors = [name for name, xy in centres.items() if math.dist(start, xy) <= .1]
        require(len(anchors) == 1 and anchors[0] not in linked, "Unbound or duplicate leader")
        name, = anchors
        tip = Point(end)
        own = bounds[name].distance(tip)
        require(own <= 6 and all(own < rect.distance(tip) for other, rect in bounds.items() if other != name),
                f"Sheet {sheet['page']} leader misses {name}")
        linked.add(name)
    for name, rect in bounds.items():
        if name not in linked:
            own = rect.distance(Point(centres[name]))
            if any(rect.distance(Point(xy)) <= own for other, xy in centres.items() if other != name):
                yield f"Page {sheet['page']}: {name} is not closest to its own stop"


def registered_stops(sheet, required):
    """Bind each independently projected stop to one printed symbol and name."""
    n = sheet["page"]
    require(Counter(a["name"] for a in sheet["labels"]) == Counter(s[0] for s in required.values()),
            f"Sheet {n} missing or unexpected name")
    require(len(sheet["symbols"]) == len(required), f"Sheet {n} missing stop")
    anchors = {}
    by_name = {label["name"]: label for label in sheet["labels"]}
    require(len(by_name) == len(required), f"Sheet {n} ambiguous stop name")
    for key, (name, xy) in required.items():
        label = by_name[name]
        rect = pdf.Rect(label["box"])
        require(rect.is_valid and not rect.is_empty and rect.height >= 8, f"Unmeasurable label {name}")
        require(label.get("id", key) == key and Point(xy).distance(box(*label["box"])) <= 100,
                f"Detached {key}")
        if "buttons" in sheet:
            require(any(name in text for text in sheet["buttons"]), f"Missing selector for {name}")
        centres = [((x0+x1)/2, (y0+y1)/2) for s in sheet["symbols"]
                   if s.get("id", key) == key for x0, y0, x1, y1 in [s["box"]]
                   if abs(x1-x0-8) < .1 and abs(y1-y0-8) < .1]
        matches = [c for c in centres if math.dist(c, xy) <= .10]
        require(len(matches) == 1, f"Sheet {n} misplaced {name}")
        anchors[name] = matches[0]
    require(len(set(anchors.values())) == len(required), "Ambiguous stop symbols")
    return anchors


def check_marks(sheets, controls, palette, *, ambiguous=None):
    """Standalone checks reject ambiguous labels. The worker records them under LBL-01."""
    defects = []
    details = []
    stream_sheets = []
    for sheet in sheets:
        n = sheet["page"]
        check = controls[n-1]
        required = check["stops"]
        if "contours" in check:
            from .pipelines import registration
            registration(sheet, check)
        if "endpoints" in check:
            from .compositions import endpoints
            endpoints(sheet["text"], *check["endpoints"])
        if "request" in check:
            from .planned import treatment
            treatment(sheet, check, palette)
            if "edition" in check["request"]["answers"]:
                from .editions import check_registration
                check_registration(sheet, check)
        require(math.dist(sheet["frame"], check.get("frame", FRAME)) <= .05, f"Sheet {n} distorted map frame")
        anchors = registered_stops(sheet, required)
        defects.extend(_attachments(sheet, anchors))
        if check.get("request", {}).get("answers", {}).get("road_clearance"):
            from .network_clearance import inspect
            detail, issues = inspect(sheet, check, anchors)
            details.append(detail)
            defects.extend(issues)
        else:
            if "press_clearance" in sheet:
                from .network_clearance import verify_links
                verify_links(sheet, anchors)
            issues = None
        # Report this on every print map with streams. Only the combined
        # clearance option turns the same finding into a placement defect.
        if "buttons" not in sheet:
            from .network_clearance import covered_streams
            drawn = any(kind == "stream" for kind, _ in check["objects"].values())
            stream_sheets.append((n, len(sheet["labels"]), covered_streams(sheet, check, issues) if drawn else None))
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
    if ambiguous is not None:
        ambiguous.extend(defects)
    elif defects:
        raise PlacementDefect(" | ".join(defects))
    observed = f"{len(sheets)} frames checked against clipped source features and stop anchors"
    if controls and "request" in controls[0]:
        request = controls[0]["request"]
        unit = "SVG units" if "buttons" in sheets[0] else "pt"
        observed += (f". Verified {request['label_pt']} {unit} labels, "
                     f"{'hatched' if request['hatch'] else 'solid'} woodland, "
                     f"{request['family']} at reference 1:{request['scale']:,}, "
                     f"{request['page_count']} of {request['answers']['page_budget']} sheets.")
    if any(found is not None for _, _, found in stream_sheets):
        from .network_clearance import stream_report
        observed = observed.removesuffix(".") + ". " + stream_report(stream_sheets)
    if details:
        observed += " " + " ".join(details)
    return observed


def _print_origin(number, position):
    """A6 page registration, in points from the upper left including bleed."""
    return (63 if number % 2 else 36), position.top


def _read_sheet_text(page, sheet, bottom, offset):
    """Keep physical baselines and font identities when checking wrapped names."""
    _, top = sheet["origin"]
    spans = (s for block in page.get_text("dict", flags=pdf.TEXT_PRESERVE_SPANS)["blocks"]
             for line in block["lines"] for s in line["spans"])
    for span in spans:
        name = " ".join(span["text"].split())
        if not name or not span.get("alpha", 255) or span.get("char_flags", 0) & 32:
            continue
        sheet["text"].append(name)
        if not top < span["origin"][1] < bottom:
            sheet["words"].append(span["bbox"])
            continue
        label = dict(name=name, box=offset(span["bbox"]), size=span["size"], color=span["color"])
        if "road_clearance" in sheet or "press_clearance" in sheet:
            label.update(font=span["font"], baseline=span["origin"][1]-top)
        sheet["labels"].append(label)


def _read_paper_rect(sheet, drawings, i, bounds, width, height, colors):
    mark = drawings[i]
    if mark["fill_opacity"]:
        sheet["paper_rects"].append(bounds)
    if "backings" not in sheet:
        return
    if "press_clearance" in sheet:
        from .compositions import check_backing
        require(pdf.Rect(bounds) in pdf.Rect(0, 0, width, height), "Label background crosses map frame")
        check_backing(drawings, i, sheet["press_clearance"], sheet["composition"], colors)
    elif "road_clearance" in sheet:
        if sheet["road_clearance"] == "5":
            require(len(mark["items"]) == 1 and not mark.get("compound_fill"), "Compound label background")
        require(abs(mark["fill_opacity"]-.86) < .001 and not mark["stroke_opacity"], "Changed label background")
    sheet["backings"].append(bounds)


def _read_stroke(sheet, drawings, i, coords, matches, symbols):
    from . import pipelines
    kinds = {"route": 2.5, "road": 1.5, "stream": 1.1, "contour": .4}
    mark = drawings[i]
    clearance = "road_clearance" in sheet or "press_clearance" in sheet
    for kind, width in kinds.items():
        if abs(mark["width"]-width) >= .01 or not matches(kind, mark["color"]):
            continue
        # A stroke retains its color at zero alpha. Reject invisible protected strokes.
        if clearance and kind in ("road", "stream"):
            require(abs(mark["stroke_opacity"]-1) < .001 and not (mark["dash"] or ([], 0))[0],
                    f"Changed {kind} stroke")
            if kind == "road":
                casing = drawings[i-1]
                weight = 2.75 if sheet.get("composition") == "folio" else 2.3
                require(i and casing["items"] == mark["items"] and matches("ink", casing["color"])
                        and abs(casing["width"]-weight) < .01 and abs(casing["stroke_opacity"]-1) < .001
                        and not (casing["dash"] or ([], 0))[0], "Changed road casing")
        elif not mark["stroke_opacity"]:
            continue
        if kind == "contour" and symbols:
            sheet["contours"].append((coords[0], pipelines.contour(mark, symbols)))
        sheet["layers"].setdefault(kind, []).append(coords)


def print_sheets(art, spec, count):
    from .compositions import placement
    from .print_stages import SHORELINE_VERSIONS, check_road_version
    from . import pipelines
    colors = spec["style"]["palette"]
    answers = {}
    if spec.get("id", "").startswith("planned-"):
        from .planned import binding
        request = binding(spec)
        answers = request["answers"]
    road_version = None
    if answers.get("road_clearance"):
        road_version = read(art, "run.json").get("versions", {}).get("road_clearance")
        check_road_version(answers, road_version)
    press_clearance = answers.get("stream_clearance") and answers.get("pipeline") == "press"
    edition, composition = answers.get("edition"), answers.get("composition")
    width, height = dimensions(spec)
    position = placement(composition, width, height)
    bottom = position.top + height
    sheets = []

    def matches(kind, color):
        return color and math.dist(color, [n / 255 for n in bytes.fromhex(colors[kind][1:])]) < .001

    with pdf.open(local(art, "atlas.pdf")) as doc:
        require(len(doc) == count, "Wrong PDF page count")
        for n, page in enumerate(doc, 1):
            left, top = _print_origin(n, position)

            def offset(rect):
                x, y, a, b = rect
                return (x-left, y-top, a-left, b-top)

            sheet = dict(page=n, origin=(left, top), media=(page.mediabox.width, page.mediabox.height),
                         frame=(), labels=[], symbols=[], layers={}, bars=[], words=[], text=[])
            sheet.update(hatches=[], hatched_key=False, leaders=[], paper_rects=[])
            if answers.get("stream_clearance"):
                sheet["backings"] = []
                if press_clearance:
                    sheet["press_clearance"] = edition
                if road_version:
                    sheet["road_clearance"] = road_version
            symbols = answers.get("symbols")
            if symbols:
                pipelines.check_colors(page, colors, (left, top, left+width, bottom))
                sheet["contours"] = []
            if composition:
                from .compositions import verify
                verify(page, position, left, width, height, colors, n, count, spec["title"], symbols)
                sheet["composition"] = composition
            if edition:
                from .editions import check
                sheet["edition"] = check(page, edition, spec["title"], bottom, left, colors, position,
                                         answers.get("pipeline"), symbols)
            _read_sheet_text(page, sheet, bottom, offset)
            drawings = page.get_drawings()
            # Leaders precede the dots in both writers. Discover attachment
            # points before classifying strokes, independent of stroke width.
            centres = [((x+u)/2, (y+v)/2) for mark in drawings if pipelines.stop_candidate(mark)
                       and mark["fill_opacity"] and matches("ink", mark["fill"])
                       for x, y, u, v in [mark["rect"]]]
            for i, d in enumerate(drawings):
                r = d["rect"]
                items = d["items"]
                if abs(r.y0-position.bar) < .1 and r.y0 == r.y1 and d["stroke_opacity"]:
                    if composition:
                        require(matches("ink", d["color"]) and abs(d["width"]-2) < .01
                                and abs(r.x0-left) < .05 and d["stroke_opacity"] == 1,
                                "Incorrect scale bar ink, thickness or position")
                    sheet["bars"].append(r.width)
                if (items[0][0] == "l" and d["stroke_opacity"] and abs(d["width"]-.35) < .01
                        and matches("stream", d["color"])):
                    if position.wood - 4.51 <= r.y0 <= r.y1 <= position.wood + 4.51:
                        sheet["hatched_key"] = True
                    else:
                        sheet["hatches"].append([(p.x-left, p.y-top) for p in items[0][1:]])
                water_fill = answers.get("road_clearance") and road_version in SHORELINE_VERSIONS and matches("water", d["fill"])
                if water_fill:
                    # The key is entirely outside. A clipped lake must not
                    # disappear from QA by extending across the neatline.
                    if r.y1 < top or r.y0 > bottom or r.x1 < left or r.x0 > left+width:
                        continue
                    require(r in pdf.Rect(left-.01, top-.01, left+width+.01, bottom+.01),
                            "Open water fill crosses map frame")
                if r.y0 < top-.01 or r.y1 > bottom+.01:
                    continue
                if items[0][0] == "re" and d["stroke_opacity"] and r.width > 300:
                    sheet["frame"] = offset(r)
                if items[0][0] == "re" and matches("paper", d["fill"]):
                    _read_paper_rect(sheet, drawings, i, offset(r), width, height, colors)
                if pipelines.stop_candidate(d) and d["fill_opacity"] and matches("ink", d["fill"]):
                    sheet["symbols"].append(dict(box=offset(r)))
                if water_fill:
                    require(abs(d["fill_opacity"]-1) < .001, "Changed open water fill")
                    # The atlas writes one linear ring per fill operator.
                    # Never connect separate subpaths across a dry gap.
                    require(not d.get("compound_fill"), "Compound open water fill")
                    if items[0][0] == "re":
                        require(len(items) == 1, "Mixed open water fill")
                        sheet["layers"].setdefault("water", []).append(list(box(*offset(r)).exterior.coords))
                    else:
                        require(all(item[0] == "l" for item in items)
                                and all(a[2] == b[1] for a, b in pairwise(items)),
                                "Unsupported or discontinuous open water fill")
                if items[0][0] != "l":
                    continue
                coords = [(p.x-left, p.y-top) for p in [items[0][1], *(item[2] for item in items)]]
                if len(items) == 1 and d["stroke_opacity"]:
                    backing = drawings[i-1]
                    paired = i and backing["items"] == items and abs(backing["width"]-2.25) < .01
                    anchored = matches("ink", d["color"]) and any(
                        math.dist(endpoint, centre) <= .1 for endpoint in items[0][1:] for centre in centres)
                    if paired or anchored or abs(d["width"]-.75) < .01:
                        require(paired and abs(d["width"]-.75) < .01
                                and matches("paper", backing["color"]) and matches("ink", d["color"])
                                and all(m["stroke_opacity"] == 1 and not (m["dash"] or ([], 0))[0]
                                        for m in (backing, d)), "Invalid label leader")
                        sheet["leaders"].append(coords)
                if d["color"] is not None:
                    _read_stroke(sheet, drawings, i, coords, matches, symbols)
                if d["fill_opacity"]:
                    for kind in ("woodland", "water"):
                        if matches(kind, d["fill"]):
                            sheet["layers"].setdefault(kind, []).append(coords+[coords[0]])
            if answers.get("road_clearance"):
                from .network_clearance import group_lines
                group_lines(sheet, road_version, request["label_pt"], int(colors["ink"][1:], 16))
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


def rasters(art, settings, spec=None):
    poppler = False
    if spec and spec.get("id", "").startswith("planned-"):
        from .planned import binding
        poppler = binding(spec)["answers"].get("rasterizer") == "poppler"
    with pdf.open(local(art, "atlas.pdf")) as doc:
        for n, page in enumerate(doc, 1):
            path = local(art, f"page-{n:02}.png")
            paper.raster(path, settings)
            with Image.open(path, formats=["PNG"]) as im:
                # The factory exports a single opaque RGB page. Converting
                # before comparison would discard alpha or a PNG tRNS key.
                im.load()
                require(im.mode == "RGB" and "transparency" not in im.info and im.n_frames == 1,
                        f"Page {n} must be a single opaque RGB PNG")
                if poppler:
                    from .print_stages import poppler_samples
                    expected = poppler_samples(page, settings["dpi"], im.size)
                else:
                    expected = page.get_pixmap(dpi=settings["dpi"]).samples
                require(im.tobytes() == expected,
                        f"Page {n} PNG differs from the PDF")
    return "All page rasters match the PDF at approved DPI"


def check_imprint(art, sheets, title, family):
    """Check what a reader sees and the identity fields exposed by local viewers."""
    path = local(art, "atlas.pdf")
    reader = PdfReader(path)
    fields = reader.metadata or {}
    allowed = {"/Title", "/Subject", "/Author", "/Producer", "/Creator", "/Keywords",
               "/CreationDate", "/ModDate", "/Trapped"}
    require(set(fields) <= allowed and fields.get("/Title") == title
            and fields.get("/Subject", "") in {"", "unspecified"}
            and all(not fields.get(k) for k in ("/Author", "/Producer", "/Creator", "/Keywords"))
            and not reader.xmp_metadata and not reader.outline and not reader.attachments
            and all(not page.get("/Annots") and not page.get("/Metadata") for page in reader.pages),
            "Identifying PDF metadata")
    header = "ROUTE OVERVIEW" if family == "overview" else "ROUTE ATLAS"
    require(not re.search(rb"chart[\W_]*chandler|reportlab|pypdf", path.read_bytes(), re.I),
            "Producer mark in PDF objects")
    for sheet in sheets:
        texts = sheet["text"]
        require((sheet.get("composition") or texts[:1] == [header]) and "Synthetic test data" in texts
                and "Fictional geography / Not for navigation" in texts,
                "Missing neutral heading, credit or navigation warning")
        require(not re.search(r"chart[\W_]*chandler|reportlab|pypdf|deterministic", " ".join(texts), re.I),
                "Producer mark in printed text")
        with Image.open(local(art, f"page-{sheet['page']:02}.png")) as image:
            image.load()  # PNG text chunks may follow pixel data.
            require(set(image.info) <= {"dpi"}, "Unexpected PNG metadata")


def layout(spec, art, count):
    sheets = print_sheets(art, spec, count)
    width, height = dimensions(spec)
    if spec.get("id", "").startswith("planned-"):
        from .planned import binding
        request = binding(spec)
        if request["answers"].get("imprint") == "neutral":
            check_imprint(art, sheets, spec["title"], request["family"])
    for sheet in sheets:
        left, _ = sheet["origin"]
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
    require_web_workspace()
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
    if spec["medium"] == "web":
        require_web_workspace()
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
              lambda: rasters(artifacts, spec["print"], spec))
        sheets = probe("PRT-03", "Safe margins with alternating binding", evidence,
                       (lambda: layout(spec, artifacts, len(plan))) if available else None)
    else:
        result = probe("WEB-01", "Offline credit, keyboard zoom and pan, reset and controls", evidence,
                       (lambda: web_sheets(spec, artifacts, len(plan))) if available else None)
        sheets, browser = result if result else (None, None)
    if sheets:
        ambiguous = []
        marks = probe("GEO-02", "All projected marks and labels in each frame", evidence,
                      lambda: check_marks(sheets, plan, spec["style"]["palette"], ambiguous=ambiguous), "0.10 pt marks")
        probe("GEO-04", "Scale from visible bars", evidence, lambda: scale(sheets, plan, browser), "1 m")
        if marks:
            expected = "No overlaps or clipping"
            network = plan[0].get("request", {}).get("answers", {}).get("road_clearance", False)
            if network:
                expected += ", backgrounds clear of roads and streams and leaders unobstructed"
            probe("LBL-01", expected, evidence,
                  lambda: label_check(sheets, plan[0]["frame"], ambiguous=ambiguous, report_all=network),
                  "measured bounds")
    probe("VIS-01", "Owner rubric review", "tests/acceptance/review.md")
    probe("RUN-01", "Repetition and recovery", "Separate comparison required")
    for key in sorted(set(spec["acceptance_checks"]) - {c["id"] for c in checks}):
        probe(key, "Evidence required", "Unavailable observations")
    return validate("qa-report", dict(version="0.1", accepted=False, checks=checks))
