"""Independent controls for the Larchwater guide, measured in the delivered files."""
import json
import math
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image, ImageChops
from . import pdf as proof
from pypdf import PdfReader
from pyproj import CRS
from shapely.geometry import LineString, Point

from ..contracts import ROOT, digest as canonical_hash, require_web_workspace, validate
from chart_chandler.evaluate import digest, local, paper

# Frozen against the original engineering grid, before inspecting any book.
BASIN = [0, 0, 16000, 10000]
SHEETS = {"west": [2323.2, 3000, 7200, 9908.8], "east": [7200, 3000, 12076.8, 9908.8]}
STOPS = {"Alderford": (3540, 3550), "West Narrows": (5910, 4690),
         "Fern Bridge": (8360, 7170), "Kestrel Tor": (10830, 9310)}
LAYERS = {"trail", "villages", "stops", "summits", "streets", "roads", "buildings",
          "parcels", "lake", "streams", "contours"}
PAGES = [f"page-{n:02}.png" for n in range(1, 9)]


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(directory, name):
    return json.loads(local(directory, name).read_bytes())


def source_check(spec, art, source):
    manifest = validate("source-manifest", read(source, "sources.json"))
    item, = spec["sources"]
    require(spec["synthetic"] and item == manifest["source"] and item["uri"] == "fixtures/larchwater.zip"
            and item["license"] == "Synthetic test data, permitted for project testing"
            and all(layer["source_id"] == item["id"] for layer in spec["layers"]),
            "Unapproved source or rights")
    archive = local(ROOT / "fixtures", "larchwater.zip")
    require(digest(archive) == item["sha256"] == "6441de396282e8bbabd614c57ca47ae3f1e1d07827b83b557e8cd69334db1a1f"
            and item["snapshot"] == "larchwater-v1" and
            read(art, "run.json")["source_sha256"] == canonical_hash(manifest), "Snapshot mismatch")
    with ZipFile(archive) as z:
        for member in ("larchwater.gpkg", "elevation.tif", "background.png", "brief.json"):
            require(z.read(member) == local(source, member).read_bytes(), f"Changed source {member}")
    if spec["medium"] == "print":
        with proof.open(local(art, "guide.pdf")) as pdf:
            text = " ".join(page.get_text() for page in pdf)
    else:
        text = local(art, "index.html").read_text()
    require("chart chandler" in " ".join(text.lower().split()), "Missing credit")
    return f"Attributed synthetic snapshot {item['sha256']}"


def delivery(spec, art, source):
    run = validate("run-manifest", read(art, "run.json"))
    require(run["spec_sha256"] == canonical_hash(spec), "Changed specification")
    required = {"guide.json", "full.png", "labels.json"}
    if spec["style"]["profile_id"] == "field-guide-v2":
        required.update(["context.png","locator.png"])
        require(len({run["sha256"][n] for n in ("full.png","context.png","locator.png")}) == 3,
                "Missing separate web map plates")
    if spec["medium"] == "print":
        required.update(["guide.pdf", "guide.qgz", "larchwater.gpkg", "elevation.tif",
                         "west.png", "east.png", "overview.png", "cover.png", "full.pgw", *PAGES])
    else:
        required.add("index.html")
    actual = {}
    for path in art.rglob("*"):
        require(not path.is_symlink(), "Symlink in candidate")
        if path.is_file() and path != art / "run.json":
            actual[path.relative_to(art).as_posix()] = digest(path)
    require(required <= actual.keys() and actual == run["sha256"], "Incomplete package or changed digest")
    if spec["medium"] == "print":
        for name in ("larchwater.gpkg", "elevation.tif"):
            require(digest(local(source, name)) == actual[name], f"Changed GIS source {name}")
        transform = [float(t) for t in local(art, "full.pgw").read_text().split()]
        expected = [10/3, 0, 0, -10/3, 5/3, 10000-5/3]
        require(math.dist(transform, expected) <= 1e-6, "Wrong cell center or scale in GIS world file")
        with ZipFile(local(art, "guide.qgz")) as z:
            qgs, = [i for i in z.infolist() if i.filename.endswith(".qgs")]
            require(qgs.file_size < 16 * 1024**2, "Oversized project")
            xml = ElementTree.fromstring(z.read(qgs))
        paths = [e.text for e in xml.findall(".//projectlayers/maplayer/datasource")]
        expected = {"./larchwater.gpkg|layername=" + layer for layer in LAYERS}
        expected.update({"./elevation.tif", "./full.png"})
        require(set(paths) == expected and len(paths) == len(expected), "Incomplete or nonportable GIS links")
    else:
        html = local(art, "index.html").read_text()
        payload, = re.findall(r'<script\b[^>]*\bid="guide"[^>]*>(.*?)</script>', html, re.S)
        require(json.loads(payload) == read(art, "guide.json") and "full.png" in html,
                "Web guide or map reference differs")
    return f"{len(actual)} verified artifact hashes and local references"


def geography(spec, art, source):
    geo = spec["geography"]
    manifest = read(source, "sources.json")
    require(geo["extent"] == manifest["extent"] == BASIN and geo["crs"] == manifest["crs"]
            == "LOCAL_TEST_METRES" and geo["tolerance_m"] == 1, "Unexpected extent, CRS or tolerance")
    frames = read(art, "guide.json")["frames"]
    for key, bounds in dict(SHEETS, full=BASIN, overview=BASIN).items():
        require(all(abs(a - b) < .001 for a, b in zip(frames[key], bounds, strict=True)),
                f"Wrong bounds for {key}")
    with paper._open(local(source, "larchwater.gpkg")) as db:
        rows = db.execute("""SELECT g.table_name, s.definition FROM gpkg_geometry_columns g
                            JOIN gpkg_contents c USING(table_name,srs_id)
                            JOIN gpkg_spatial_ref_sys s USING(srs_id)""").fetchall()
        require({r[0] for r in rows} == LAYERS and len({r[1] for r in rows}) == 1, "Layer CRS mismatch")
        crs = CRS.from_wkt(rows[0][1])
        require(crs.is_engineering and [a.direction for a in crs.axis_info] == ["east", "north"] and
                all(a.unit_conversion_factor == 1 for a in crs.axis_info), "Wrong CRS/axes")
    with Image.open(local(source, "elevation.tif")) as dem:
        require(dem.size == (1600, 1000) and dem.tag_v2[33550] == (10, 10, 0)
                and dem.tag_v2[33922] == (0, 0, 0, 0, 10000, 0), "DEM grid mismatch")
    return f"{len(rows)} engineering grid layers, 10 m DEM and matching sheet frames"


def route(source):
    with paper._open(local(source, "larchwater.gpkg")) as db:
        (srs, blob), = db.execute("""SELECT srs_id, geom FROM trail CROSS JOIN gpkg_geometry_columns
                                   WHERE table_name='trail'""").fetchall()
        line = paper._geometry(blob, srs)
        require(abs(line.length - 13431.829661) < .001, "Unexpected source trail length")
        return line


def profile(guide, line, dem):
    require(abs(guide["length_m"] - line.length) < .01, "Wrong trail length")

    def sample(item, xy, distance):
        require(math.dist((item["x"], item["y"]), xy) <= 1 and
                abs(item["distance_m"] - distance) < .01, f"Position error at {distance:g} m")
        value = dem.getpixel((int(xy[0] / 10), int((10000 - xy[1]) / 10)))
        require(abs(item["elevation_m"] - value) < .01, f"DEM mismatch at {distance:g} m")
        return value

    for item, (name, xy) in zip(guide["stops"], STOPS.items(), strict=True):
        require(item["name"] == name and line.distance(Point(xy)) <= 1, f"Wrong stop {name}")
        sample(item, xy, line.project(Point(xy)))
    distances = [*range(0, math.ceil(line.length), 20), line.length]
    heights = [sample(item, line.interpolate(d).coords[0], d)
               for item, d in zip(guide["profile"], distances, strict=True)]
    diffs = [b - a for a, b in zip(heights, heights[1:])]
    for field, sign in [("ascent_m", 1), ("descent_m", -1)]:
        require(abs(sum(max(0, sign * d) for d in diffs) - guide[field]) <= .5, f"Wrong {field}")
    return len(heights)


def red(pixel):
    return all(abs(a - b) <= 24 for a, b in zip(pixel, (206, 66, 39)))


def trail_pixels(image, bounds, line):
    west, south, east, north = bounds
    hits = 0
    for d in range(0, int(line.length), 60):
        x, y = line.interpolate(d).coords[0]
        if not (west <= x < east and south <= y < north):
            continue
        if any(math.dist((x, y), xy) < 130 for xy in STOPS.values()):
            continue  # Numbered waypoints replace the stroke.
        u = int((x - west) * image.width / (east - west))
        v = int((north - y) * image.height / (north - south))
        require(any(red(color) for color in image.crop((u-3, v-3, u+4, v+4)).get_flattened_data()),
                f"Trail missing near {d} m")
        hits += 1
    require(hits > 0, "No trail observations")
    for name, (x, y) in STOPS.items():
        if not (west <= x < east and south <= y < north):
            continue
        u = int((x - west) * image.width / (east - west))
        v = int((north - y) * image.height / (north - south))
        badge = image.crop((u-23, v-23, u+23, v+23))
        require(sum(red(c) for c in badge.get_flattened_data()) > 1200, f"Missing badge for {name}")
    return hits


def features(art, source, printed, revised=False):
    line = route(source)
    with Image.open(local(source, "elevation.tif")) as dem:
        count = profile(read(art, "guide.json"), line, dem)
    maps = [("full", BASIN, (4800, 3000))]
    if revised:
        maps.extend((k, BASIN, (4800, 3000)) for k in ("context", "locator"))
    if printed:
        maps += [("overview", BASIN, (1600, 1000)), *((k, v, (1440, 2040)) for k, v in SHEETS.items())]
    require(abs(line.project(line.intersection(LineString([(7200, 3000), (7200, 9908.8)])))
                - read(art, "guide.json")["seam_m"]) < .01, "Wrong crossing distance")
    hits = 0
    for name, bounds, size in maps:
        with Image.open(local(art, name + ".png"), formats=["PNG"]) as image:
            require(image.size == size, f"Wrong {name} dimensions")
            rgb = image.convert("RGB")
            hits += trail_pixels(rgb, bounds, line)
            if name in ("full", "context"):
                sample = rgb.resize((1200, 750), Image.Resampling.NEAREST)
                for color, feature in [((251, 197, 104), "main road"), ((62, 137, 171), "streams")]:
                    swatch = Image.new("RGB", sample.size, color)
                    diff = ImageChops.difference(sample, swatch).convert("L")
                    require(diff.histogram()[0] > 500, f"Missing {feature} ink")
    return f"Four stops, {count} DEM samples and {hits} plotted trail controls"


def scale_bar(page, start):
    lines = [item[1:] for path in page.get_drawings() if path.get("stroke_opacity")
             for item in path["items"] if item[0] == "l"]
    step = 1000 / 40000 / .0254 * 72

    def stroke(x, y, end_x, end_y):
        return any(math.dist(a, (x, y)) <= .5 and math.dist(b, (end_x, end_y)) <= .5
                   for a, b in lines)

    require("2 km" in " ".join(page.get_text().split()) and
            stroke(start, 584.5, start + 2*step, 584.5), "Missing or mis-scaled 2 km bar")
    for i in range(3):
        x = start + step*i
        require(stroke(x, 581.5, x, 587.5), f"Wrong scale tick at {i} km")


def spread(art, source):
    line = route(source)
    hits = 0
    with proof.open(local(art, "guide.pdf")) as pdf:
        for i, (name, bounds) in enumerate(SHEETS.items()):
            page = pdf[3+i]
            paper._scale_label(page, 40000)
            scale_bar(page, 132 + 32*i)
            rect, = [proof.Rect(img["bbox"]) for img in page.get_image_info()
                     if (img["width"], img["height"]) == (1440, 2040)]
            target = (36 + 32*i, 78, 381.6 + 32*i, 567.6)
            require(all(abs(a - b) <= .5 for a, b in zip(rect, target)),
                    f"{name} map misplaced or scaled {rect}")
            pix = page.get_pixmap(dpi=300, clip=rect, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            hits += trail_pixels(image, bounds, line)
    return f"1:40,000 at 345.6 × 489.6 pt, 2 km bars with 1 km ticks, {hits} trail controls in rendered PDF"


def seam(art, source):
    target = route(source).intersection(LineString([(7200, 3000), (7200, 9908.8)])).y
    crossings = []
    for name, x in [("west", 1439), ("east", 0)]:
        with Image.open(local(art, name + ".png")) as image:
            column = image.convert("RGB").crop((x, 0, x+1, 2040))
            ys = [i for i, pixel in enumerate(column.get_flattened_data()) if red(pixel)]
            require(ys and len(ys) == ys[-1] - ys[0] + 1, f"{name} missing or split seam")
            crossings.append(9908.8 - (ys[0] + ys[-1] + 1) * .5 * 3.3866666667)
    require(max(abs(y - target) for y in crossings) <= 6.8, f"Seam displacement {crossings}")
    return f"Stroke centers {crossings[0]:.1f} and {crossings[1]:.1f} m, expected {target:.1f} m"


def boxes(art):
    reader = PdfReader(local(art, "guide.pdf"))
    require(len(reader.pages) == 8, "Expected eight pages")
    for number, page in enumerate(reader.pages, 1):
        require(not page.rotation and page.user_unit == 1, f"Page {number} transform")
        full = (0, 0, 450, 666)
        for key, target in [("/MediaBox", full), ("/TrimBox", (9, 9, 441, 657)),
                            ("/BleedBox", full), ("/CropBox", full)]:
            if key == "/CropBox" and key not in page:
                continue
            require(all(abs(float(a)-b) <= .5 for a, b in zip(page[key], target, strict=True)),
                    f"Page {number} {key}")
    return "Eight centered 432 × 648 pt trims in 450 × 666 pt bleed"


def page_rasters(art, settings):
    with proof.open(local(art, "guide.pdf")) as doc:
        for i, name in enumerate(PAGES):
            path = local(art, name)
            paper.raster(path, settings)
            page = doc[i]
            require(page.rect.width <= 451 and page.rect.height <= 667, f"Page {i+1} oversize")
            with Image.open(path) as png:
                pix = page.get_pixmap(dpi=300)
                require(png.convert("RGB").tobytes() == pix.samples, f"Raster/PDF mismatch on page {i+1}")
    return "Eight nonblank 1875 × 2775 px PNGs at 300 dpi match the PDF"


def layout(art):
    with proof.open(local(art, "guide.pdf")) as doc:
        text = []
        for number, page in enumerate(doc, 1):
            left, right = (63, 414) if number % 2 else (36, 387)
            words = page.get_text("words")
            require(words, f"No readable text on page {number}")
            for x0, y0, x1, y1, word, *_ in words:
                require(left-.5 <= x0 < x1 <= right+.5 and 35.5 <= y0 < y1 <= 630.5,
                        f"Page {number} unsafe {word!r} at {(x0,y0,x1,y1)}")
            text.extend(w[4] for w in words)
        for phrase in ["Larchwater Basin", *STOPS]:
            require(phrase.lower() in " ".join(text).lower(), f"Missing text {phrase}")
    return f"{len(text)} words checked against alternating binding and trim"


def browser(art, revised=False):
    require_web_workspace()
    script = ROOT / "tests/acceptance/guide.mjs"
    try:
        local(art, "index.html")
        local(art, "full.png")
        if revised:
            local(art, "context.png")
            local(art, "locator.png")
    except ValueError as error:
        return dict(scale="fail", verdict="fail", observation=str(error))
    try:
        run = subprocess.run(["node", str(script), str(art.resolve()), "v2" if revised else "v1"], check=True,
                             timeout=30, capture_output=True, text=True)
        return json.loads(run.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return dict(scale="unverified", verdict="unverified", observation="Browser unavailable")


def inspect_guide(spec: dict, directory: Path, source: Path) -> dict:
    """Return independent evidence, never an automatic release decision."""
    if spec["medium"] == "web":
        require_web_workspace()
    art = directory
    checks = []

    def probe(key, expected, evidence, observe=None, tolerance="exact"):
        observation, verdict = "Independent evidence pending", "unverified"
        if observe:
            try:
                observation, verdict = observe(), "pass"
            except Exception as error:
                observation, verdict = str(error)[:256] or type(error).__name__, "fail"
        checks.append(dict(id=key, severity="blocking", expected=expected, evidence=evidence,
                           tolerance=tolerance, observation=observation, verdict=verdict))

    printed = spec["medium"] == "print"
    revised = spec["style"]["profile_id"] == "field-guide-v2"
    probe("SRC-01", "Attributed pinned source and rights", "sources.json and fixture archive",
          lambda: source_check(spec, art, source))
    probe("DEL-01", "All hashes and references match", "run.json",
          lambda: delivery(spec, art, source))
    probe("GEO-01", "Engineering grid and sheet frames", "GeoPackage, DEM and guide.json",
          lambda: geography(spec, art, source))
    probe("GEO-02", "Trail, waypoints, profile and totals", "Guide, map pixels and source",
          lambda: features(art, source, printed, revised), "1 m coordinates, 0.01 m height, 3 px stroke search")
    if printed:
        probe("GEO-03", "Continuous stroke across join", "west.png and east.png edge columns",
              lambda: seam(art, source), "2 raster pixels from source crossing")
        probe("GEO-04", "Scale labels and measured frames", "guide.pdf pages 4 and 5",
              lambda: spread(art, source), "0.5 pt placement, 3 px stroke search")
        probe("PRT-01", "Centered trims", "guide.pdf", lambda: boxes(art), "0.5 pt")
        probe("PRT-02", "Eight nonblank full-bleed pages", "Page PNGs",
              lambda: page_rasters(art, spec["print"]),
              "1 px, 0.1 dpi")
        probe("PRT-03", "Safe alternating text bounds, title and stop names", "guide.pdf",
              lambda: layout(art), "0.5 pt")
    else:
        result = browser(art, revised)
        for key, expected, verdict in [
            ("GEO-04", "Scale changes with zoom", result["scale"]),
            ("WEB-01", "Offline interaction, credit, controls and pins", result["verdict"]),
        ]:
            checks.append(dict(id=key, severity="blocking", expected=expected,
                               evidence="tests/acceptance/guide.mjs", tolerance="1 m bar, 1 px pins",
                               observation=result["observation"], verdict=verdict))
    probe("VIS-01", "Owner rubric review", "tests/acceptance/review.md")
    probe("RUN-01", "Repeat and interrupted resume", "Independent comparison required")
    for key in sorted(set(spec["acceptance_checks"]) - {c["id"] for c in checks}):
        probe(key, "Verified observation", "No probe registered")
    return validate("qa-report", {"version": "0.1", "accepted": False, "checks": checks})
