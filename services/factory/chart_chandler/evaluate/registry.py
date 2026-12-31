"""Independent atlas diagnostics. No producer imports, job state or acceptance authority."""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from itertools import groupby
import json
import math
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject
from reportlab.pdfgen.canvas import Canvas

from . import pdf
from .color import delta_e00
from pyproj import Transformer
from shapely import affinity, box, transform
from shapely.geometry import shape

from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate import atlas, local


# A6 controls for the three existing editions. A changed treatment needs its own version.
_ROLES = "paper ink water land route road stream contour woodland".split()
_PROFILES = {
    "atlas-survey-v1": ("Field survey", "crossings", "FBF9EE 183C35 A6D8E0 F4EEDC B5361D FFF9E7 327D96 BE9E77 D4E3C9"),
    "atlas-ink-v1": ("Ink", "reproduction", "FFFFFF 151515 CCCCCC FDFDFD 111111 FFFFFF 555555 BBBBBB E6E6E6"),
    "atlas-heath-v1": ("Heath", "woodland", "FAF4EB 302337 9DCED0 F5E2C6 61245F FFFDF5 316780 BB926B BFCBAB"),
}
_LEGEND = dict(route="Trail", stop="Stop", road="Road", stream="Stream",
               water="Water", contour="Contour", woodland="Woodland")
SCALES = (20000, 25000, 30000, 40000, 50000)
# Keep the historical experiment cohort separate from future series registrations.
_BLIND_SERIES = ("copper-vale", "juniper-wash")


def _palette(key):
    return {k: "#" + v for k, v in zip(_ROLES, _PROFILES[key][2].split(), strict=True)}


# Full-severity linear RGB transforms from Machado, Oliveira & Fernandes (2009).
# Diagnostic approximations for sRGB proofing, not predictions of reader success.
_SIMULATIONS = {
    "unaltered": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "protan": ((.152286, 1.052583, -.204868), (.114503, .786281, .099216), (-.003882, -.048116, 1.051998)),
    "deutan": ((.367322, .860646, -.227968), (.280085, .672501, .047413), (-.011820, .042940, .968881)),
    "tritan": ((1.255528, -.076749, -.178779), (-.078411, .930809, .147602), (.004733, .691367, .303900)),
}


def _lab(hex_color, matrix):
    def linear(v):
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4

    def f(v):
        return v ** (1/3) if v > (6/29)**3 else v / (3*(6/29)**2) + 4/29

    rgb = [linear(v/255) for v in bytes.fromhex(hex_color[1:])]
    r, g, b = [max(0, min(1, sum(x*y for x, y in zip(row, rgb)))) for row in matrix]
    x = f((.4124564*r + .3575761*g + .1804375*b) / .95047)
    y = f(.2126729*r + .7151522*g + .072175*b)
    z = f((.0193339*r + .119192*g + .9503041*b) / 1.08883)
    return 116*y - 16, 500*(x-y), 200*(y-z)


_LEGACY = "atlas-exploration-1"
_CURRENT = "atlas-exploration-2"
_LEGACY_PAIRS = (("route", "stream"), ("water", "woodland"), ("land", "woodland"))
_PAIRS = (*_LEGACY_PAIRS, ("ink", "paper"))


def palette_metrics(colors, *, version=_CURRENT):
    """Compare swatches under each simulation. Keep both lightness checks unchanged."""
    if version not in (_LEGACY, _CURRENT):
        raise ValueError("Unknown palette measurement version")
    metrics = {}
    for name, matrix in _SIMULATIONS.items():
        lab = {k: _lab(v, matrix) for k, v in colors.items()}
        row = metrics[name] = {}
        for first, second in (_LEGACY_PAIRS if version == _LEGACY else _PAIRS):
            pair = f"{first}_{second}"
            distance = math.dist(lab[first], lab[second])
            if version == _LEGACY:
                row[f"{pair}_deltaE"] = round(distance, 2)
            else:
                row[f"{pair}_delta_e76"] = distance
                row[f"{pair}_delta_e00"] = delta_e00(lab[first], lab[second])
        row["route_land_deltaL"] = round(lab["land"][0] - lab["route"][0], 2)
        row["water_woodland_gray_deltaL"] = round(abs(lab["water"][0] - lab["woodland"][0]), 2)
    return metrics


def _colorimetry():
    return dict(conversion="sRGB to CIELAB", white="D65", ranking="CIEDE2000",
                comparison="CIE76", kL=1, kC=1, kH=1)


def verify_colors(plan):
    """Cross-check color scores and choices independently of the planner's own replay."""
    try:
        legacy = plan["version"] == _LEGACY
        if legacy:
            if "colorimetry" in plan:
                raise ValueError("Unexpected legacy color metadata")
        elif plan["version"] != _CURRENT or digest(plan["colorimetry"]) != digest(_colorimetry()):
            raise ValueError("Unknown exploration or color method")

        task = plan["brief"]["task"]
        pair = {"crossings": "route_stream", "woodland": "land_woodland", "reproduction": "ink_paper"}[task]
        baseline = "atlas-ink-v1" if task == "reproduction" else "atlas-survey-v1"
        constraint = "grayscale" if task == "reproduction" else "color"
        if plan["brief"]["baseline"] != baseline or plan["brief"]["constraint"] != constraint:
            raise ValueError("Wrong palette baseline or constraint")
        if type(plan["limit"]) is not int or not 1 <= plan["limit"] <= len(_PROFILES):
            raise ValueError("Unexpected palette limit")
        primary = plan["series_profile"] or baseline
        scores = {}
        for key in _PROFILES:
            if task == "reproduction" and key != "atlas-ink-v1":
                continue
            if plan["series_profile"] and key != primary:
                continue
            row = palette_metrics(_palette(key))["unaltered"]
            de76 = row[f"{pair}_delta_e76"]
            scores[key] = ({"delta_e76": round(de76, 2)} if legacy else
                           {"delta_e76": de76, "delta_e00": row[f"{pair}_delta_e00"]})

        metric = "delta_e76" if legacy else "delta_e00"
        alternatives = sorted((k for k in scores if k != primary), key=lambda k: -scores[k][metric])
        expected = [primary, *alternatives][:plan["limit"]]
        if (Counter(c["profile_id"] for c in plan["candidates"]) != Counter(expected)
                or set(plan["excluded"]) != _PROFILES.keys() - set(expected)):
            raise ValueError("Unexpected palette shortlist")
        if plan["selected"] != max(expected, key=lambda k: scores[k][metric]):
            raise ValueError("Wrong palette selection")
        for candidate in plan["candidates"]:
            if legacy and "delta_e00" in candidate:
                raise ValueError("Unexpected legacy CIEDE2000 value")
            for name, value in scores[candidate["profile_id"]].items():
                # Independent implementations can differ in the last bits.
                actual = candidate[name]
                if type(actual) not in (int, float) or not math.isclose(actual, value, rel_tol=0, abs_tol=1e-10):
                    raise ValueError(f"Incorrect {name} in palette comparison")
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Incomplete palette comparison") from exc


def _report(version=_CURRENT):
    report = dict(accepted=False, verdict="unverified", observations=[], findings=[], palette={}, sha256=None)
    if version == _CURRENT:
        report["colorimetry"] = _colorimetry()
    elif version != _LEGACY:
        raise ValueError("Unknown palette measurement version")
    return report


def _fault(report, page, element, detail):
    report["findings"].append(dict(page=page, element=element, observation=str(detail)[:250]))
    report["verdict"] = "fail"


def inspect_profile(profile, *, version=_CURRENT):
    """Fail on malformed or unapproved profile values even if the producer rehashed them."""
    result = _report(version)
    try:
        key = profile["profile_id"]
        title, purpose, _ = _PROFILES[key]
        expected = dict(
            profile_id=key, revision=1, title=title, purpose=purpose, palette=_palette(key),
            grayscale=key == "atlas-ink-v1", scales=list(SCALES),
            media=["print", "web"], license="Synthetic test data, permitted for project testing",
            permitted_use="local-synthetic-test", legend=_LEGEND,
            roles={k: dict(route="focus", stop="reference").get(k, "context") for k in _LEGEND},
            symbols=dict(route="cased-line", stop="circle", road="double-line", stream="line",
                         water="fill", contour="line", woodland="fill"),
            typography=dict(family="Arial", print_pt=11, web_svg_units=11),
            layout=dict(print="spread", web="viewport", overlap=.2, frame_pt=[342, 468]))
        expected["sha256"] = digest(expected)
        result["sha256"] = digest({k: v for k, v in profile.items() if k != "sha256"})
        for field in sorted(set(expected) | set(profile)):
            if field not in profile or field not in expected or digest(expected[field]) != digest(profile[field]):
                _fault(result, None, field, "Profile differs from the independent revision 1 control")
        if not result["findings"]:
            result["palette"] = palette_metrics(profile["palette"], version=version)
            if min(v["route_land_deltaL"] for v in result["palette"].values()) <= 0:
                _fault(result, None, "hierarchy", "Trail must be darker than land")
            else:
                result.update(verdict="pass", observations=[purpose, "Pinned revision, symbols, media and scales"])
    except (KeyError, TypeError, ValueError) as exc:
        _fault(result, None, "profile", exc)
    return result


@lru_cache(maxsize=2)
def _controls(slug, raw):
    """Independently project the frozen vertices and clip each sheet about the route midpoint."""
    if sha256(raw).hexdigest() != atlas.PINS[f"fixtures/{slug}.geojson"]:
        raise ValueError("Atlas control digest differs")
    project = Transformer.from_crs(atlas.CRS, atlas.PROJECTED_CRS, always_xy=True)
    geo = {}
    for feature in json.loads(raw)["features"]:
        prop = feature["properties"]
        geom = transform(shape(feature["geometry"]), project.transform, interleaved=False)
        geo[feature["id"]] = (prop["kind"], prop["name"], geom)
    series = atlas.SOURCES[slug]
    n = series.sheets
    unit = 72 / (.0254 * series.scale)
    center = geo["route"][2].envelope.centroid
    sheets = []
    for i in range(n):
        dx = 171 + (n-1-2*i)*.4*342 - center.x*unit
        dy = 234 + center.y*unit
        area = box(0, 0, 342, 468)
        objects, stops = {}, {}
        for key, (kind, name, geom) in geo.items():
            placed = affinity.affine_transform(geom, [unit, 0, 0, -unit, dx, dy]).intersection(area)
            if placed.is_empty:
                continue
            objects[key] = (kind, placed)
            if kind == "stop" and .08 <= placed.x/342 <= .92 and .08 <= placed.y/468 <= .92:
                stops[key] = name, (placed.x, placed.y)
        sheets.append(dict(objects=objects, stops=stops, unit=unit, scale=series.scale))
    return sheets


def _visible(page, control, colors, result):
    """Sample composited ink, including overpainting that PDF vector extraction misses."""
    number = page.number + 1
    left = 63 if number % 2 else 36
    pix = page.get_pixmap(dpi=300, colorspace=pdf.csRGB)
    scale = 300 / 72
    rgb = {k: tuple(bytes.fromhex(v[1:])) for k, v in colors.items()}

    def near(x, y, role):
        return math.dist(pix.pixel(int(x*scale), int(y*scale)), rgb[role]) < 4

    def readable(rect):
        region = image.crop(tuple(round(v*scale) for v in rect))
        histogram = region.getcolors(maxcolors=region.width * region.height)
        return any(count > 5 and math.dist(color, rgb["ink"]) <= 4 for count, color in histogram)

    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    route = control["objects"]["route"][1]
    # Every ~1 pt of arc, with a 6 pt exclusion around stop halos and the frame.
    probes = []
    for t in range(6, int(route.length)-6):
        point = route.interpolate(t)
        if all(math.dist((point.x, point.y), xy) > 6 for _, xy in control["stops"].values()):
            probes.append(near(left+point.x, 92+point.y, "route"))
        else:
            probes.append(None)
    fraction = probes.count(True) / max(1, len(probes)-probes.count(None))
    longest = max((len(list(group)) for value, group in groupby(probes) if value is False), default=0)
    # Reject a run of six obscured samples (~2 mm), even if the rest of the route is intact.
    if fraction < .95 or longest >= 6:
        _fault(result, number, "trail", f"{fraction:.1%} visible, longest gap {longest} samples")
    for name, (x, y) in control["stops"].values():
        if not near(left+x, 92+y, "ink"):
            _fault(result, number, "stop", f"Covered stop symbol at {name}")
        boxes = page.search_for(name)
        if not boxes or not all(readable(rect) for rect in boxes):
            _fault(result, number, "label", f"Missing or covered stop name at {name}")
    words = {w[4]: w[:4] for w in page.get_text("words") if 590 < w[1] < 611}
    if set(words) != set(_LEGEND.values()):
        _fault(result, number, "legend", "Missing or false key label")
    for role, name in _LEGEND.items():
        if name in words:
            x = words[name][0]-10
            if not readable(words[name]) or not near(x, 603, "ink" if role == "stop" else role):
                _fault(result, number, "legend", f"{name} swatch or lettering obscured or incorrect")
    if not near(left+30, 581, "ink") or not all(
            any(readable(rect) for rect in page.search_for(text)) for text in ("500 m", f'1:{control["scale"]:,}')):
        _fault(result, number, "scale", "Hidden bar or incorrect scale label")
    result["observations"].append(dict(page=number, stops=len(control["stops"]), route_samples=len(probes)-probes.count(None),
                                       route_visible=round(fraction, 4), longest_gap=longest, legend_words=sorted(words)))


def _inspect(raw, slug, key):
    result = _report()
    result["sha256"] = sha256(raw).hexdigest()
    try:
        colors = _palette(key)
        result["palette"] = palette_metrics(colors)
        series = atlas.SOURCES[slug]
        if series.group != "standard":
            raise ValueError("Reviewed print proposal required")
        count = series.sheets
        controls = _controls(slug, local(ROOT/"fixtures", slug+".geojson").read_bytes())
        # Reuse A6's original extraction on this exact byte snapshot, never a mutable candidate path.
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder/"atlas.pdf").write_bytes(raw)
            sheets = atlas.print_sheets(folder, {"style": {"palette": colors}}, count)
        with pdf.open(stream=raw, filetype="pdf") as doc:
            for page, sheet, control in zip(doc, sheets, controls, strict=True):
                n = sheet["page"]
                if (page.rotation or math.dist(tuple(page.trimbox), (9, 9, 441, 657)) >= .5
                        or any(math.dist(tuple(r), (0, 0, 450, 666)) >= .5
                               for r in (page.mediabox, page.cropbox, page.bleedbox, page.rect))):
                    _fault(result, n, "sheet", "Clipped sheet, wrong trim or bleed")
                    continue
                if slug.replace("-", " ").title() not in sheet["text"] or "Synthetic test data" not in sheet["text"]:
                    _fault(result, n, "identity", "Missing or incorrect title or credit")
                for element, fn, args in [
                    ("marks", atlas.check_marks, ([sheet], controls, colors)),
                    ("labels", atlas.label_check, ([sheet],)),
                    ("scale", atlas.scale, ([sheet], [control], None)),
                ]:
                    try:
                        fn(*args)
                    except ValueError as exc:
                        _fault(result, n, element, exc)
                _visible(page, control, colors, result)
        if not result["findings"]:
            result["verdict"] = "pass"
    except (KeyError, OSError, ValueError, RuntimeError, IndexError) as exc:
        result.update(verdict="unverified", error=str(exc)[:250] or type(exc).__name__)
    return result


def inspect_pdf(path: Path, slug: str, profile_id: str):
    """Supplementary print evidence only. Preserve the existing independent acceptance gates."""
    path = Path(path)
    try:
        raw = local(path.parent, path.name).read_bytes()
    except (OSError, ValueError) as exc:
        return _report() | {"error": str(exc)[:250]}
    return _inspect(raw, slug, profile_id)


def _alter(raw, page_no, case):
    """Modify one serialized page. Only the resulting PDF goes to the classifier."""
    if case == "clean":
        return raw
    writer = PdfWriter(clone_from=BytesIO(raw))
    target = writer.pages[page_no - 1]
    with pdf.open(stream=raw) as doc:
        page = doc[page_no - 1]
        left = 63 if page_no % 2 else 36
        height = page.rect.height
        overlay = BytesIO()
        ink = Canvas(overlay, pagesize=(page.rect.width, height), invariant=1)

        def cover(rect, color):
            ink.setFillColorRGB(*color)
            ink.rect(rect.x0, height-rect.y1, rect.width, rect.height, stroke=0, fill=1)

        if case == "folio":
            # A legitimate typographic decoration outside the map and key.
            ink.setStrokeColorRGB(.2, .2, .2)
            ink.setLineWidth(.4)
            ink.line(left, height-50, left+100, height-50)
        elif case == "wrong-key":
            water = page.search_for("Water")[0]
            cover(pdf.Rect(water.x0-16, 598, water.x0-3, 607), (.5, 0, .1))
        elif case == "false-scale":
            # The atlas denominator is a single text-show operator. Remove it
            # before painting a false one so the old label cannot be extracted.
            scale, = [span for span in page.marks.spans if span["text"] == "1:20,000"]
            stream = target.get_contents()
            operations = list(stream.operations)
            shows = [i for i, (_, op) in enumerate(operations) if op in (b"Tj", b"TJ", b"'", b'"')]
            del operations[shows[scale["show"]]]
            stream.operations = operations
            target.replace_contents(stream)
            x, y = scale["origin"]
            ink.setFont("Helvetica", 8)
            ink.drawString(x, height-y, "1:30,000")
        elif case == "covered-stop":
            symbol = next(d["rect"] for d in page.get_drawings()
                          if d["items"][0][0] == "c" and 92 < d["rect"].y0 < 550)
            cover(symbol, (1, 1, 1))
        elif case == "hidden-name":
            rect = next(w[:4] for w in page.get_text("words") if 92 < w[1] < 550)
            span = next(r for r in page.get_text("blocks") if pdf.Rect(rect) in pdf.Rect(r[:4]))
            cover(pdf.Rect(span[:4]), (1, 1, 1))
        elif case == "faint-trail":
            trail = next(d for d in page.get_drawings() if d["width"] == 2.5 and 92 < d["rect"].y0 < 550)
            ink.setLineWidth(3)
            ink.setStrokeColorRGB(.96, .96, .96)
            path = ink.beginPath()
            start = trail["items"][0][1]
            path.moveTo(start.x, height-start.y)
            for _, _, end in trail["items"]:
                path.lineTo(end.x, height-end.y)
            ink.drawPath(path)
        elif case == "clipped-sheet":
            target.trimbox = RectangleObject([20, 9, 441, 657])
        else:
            raise ValueError("Unknown perturbation")
    if case != "clipped-sheet":
        ink.save()
        target.merge_page(PdfReader(overlay).pages[0])
    output = BytesIO()
    writer.write(output)
    changed = output.getvalue()
    if case == "false-scale":
        with pdf.open(stream=changed) as doc:
            text = doc[page_no-1].get_text()
            if "1:20,000" in text or "1:30,000" not in text:
                raise ValueError("Failed to replace the denominator")
    return changed


def blind_suite(paths, seed=731):
    """Seeded, shuffled two-valley print benchmark, never an operator decision.

    Denominators are observed cases and seeded faults, not extrapolated estimates.
    Unreadable cases count as abstentions and cannot make the suite pass.
    """
    if set(paths) != {(s, k) for s in _BLIND_SERIES for k in _PROFILES}:
        raise ValueError("Need the two complete three-treatment series")
    controls = {"clean": None, "folio": None, "wrong-key": "legend", "false-scale": "scale",
                "covered-stop": "stop", "hidden-name": "label", "faint-trail": "trail", "clipped-sheet": "sheet"}
    random = Random(seed)
    challenge, answers = [], {}
    for (slug, profile), path in sorted(paths.items()):
        path = Path(path)
        raw = local(path.parent, path.name).read_bytes()
        for case, element in controls.items():
            page = random.randint(1, atlas.SOURCES[slug].sheets)
            blob = _alter(raw, page, case)
            code = sha256(blob).hexdigest()
            if code in answers:
                raise ValueError("Repeated challenge digest")
            answers[code] = (case, page if element else None, element)
            challenge.append((blob, slug, profile))
    random.shuffle(challenge)
    # Generate all predictions before retrieving any ground-truth labels.
    scored = [(_inspect(blob, slug, profile), slug, profile) for blob, slug, profile in challenge]
    cases, counts = [], Counter()
    for result, slug, profile in scored:
        case, page, element = answers[result["sha256"]]
        verdict = result["verdict"]
        faulty = element is not None
        localized = any(x["page"] == page and x["element"] == element for x in result["findings"])
        outcome = ("abstained" if verdict == "unverified" else
                   "detected" if faulty and verdict == "fail" else
                   "false_accept" if faulty else
                   "false_reject" if verdict == "fail" else "clean")
        counts[outcome] += 1
        counts["faults"] += int(faulty)
        counts["localized"] += int(localized and faulty)
        cases.append(dict(sha256=result["sha256"], source=slug, profile_id=profile, perturbation=case,
                          expected_page=page, expected_element=element, verdict=verdict, outcome=outcome,
                          localized=localized if faulty else None, findings=result["findings"]))
    found = counts["detected"]
    return dict(
        accepted=False, verdict="pass" if counts["localized"] == found == counts["faults"]
        and not counts["false_reject"] and not counts["abstained"] else "fail",
        seed=seed, cases=cases, total=len(cases), faults=counts["faults"], detected=found,
        localized=counts["localized"], false_accepts=counts["false_accept"], false_rejects=counts["false_reject"],
        abstentions=counts["abstained"], precision=found/max(1, found+counts["false_reject"]),
        recall=found/counts["faults"], diagnosis="unverified", repair="unverified",
        limits="Finite print perturbations only. No aesthetic or reader-study verdict.")
