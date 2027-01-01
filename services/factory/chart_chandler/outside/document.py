"""Measure a PDF or flat image against its intended print size.

PDFium reads the file, so rotation, CMYK ink and nested forms need no special case.
Anything it cannot measure is listed as unchecked and never treated as a pass.
"""
from collections import Counter, defaultdict
from ctypes import byref, c_double, c_float, c_int, c_uint, c_void_p, cast
from io import BytesIO
import math

import numpy as np
from PIL import Image
import pypdfium2 as pdfium
import pypdfium2.raw as raw_pdf
from pypdf import PdfReader

from ..pdf_support import PDFIUM_LOCK, raster
from .color import confusable, contrast, dominant, hex_color, over

LIMITS = {
    "page_size_tolerance_pt": 4.5, "text_serious_pt": 5, "text_moderate_pt": 6,
    "image_serious_ppi": 150, "image_moderate_ppi": 225, "line_moderate_pt": .2,
    "text_contrast": 4.5, "text_contrast_serious": 3, "large_text_pt": 18, "line_contrast_minor": 1.5,
}
MAX_PAGES, MAX_OBJECTS, MAX_PIXELS = 50, 200_000, 400_000_000


def _box(page, size, left, bottom, right, top):
    """Page coordinates to pixels from the top left, including any page rotation."""
    points = []
    for x, y in ((left, bottom), (right, top)):
        px, py = c_int(), c_int()
        raw_pdf.FPDF_PageToDevice(page, 0, 0, *size, 0, x, y, byref(px), byref(py))
        points.append((px.value, py.value))
    (a, b), (c, d) = points
    return [min(a, c), min(b, d), max(a, c), max(b, d)]


def _off_page(box, size):
    """Whether something was left in the file beyond the page edge, so it never prints."""
    return box[2] < 0 or box[3] < 0 or box[0] > size[0] or box[1] > size[1]


def _texts(page, size, unit):
    """One row per text object: its characters, printed size, ink and pixel bounds."""
    textpage = page.get_textpage()
    groups, rows = {}, []
    for i in range(textpage.count_chars()):
        obj = raw_pdf.FPDFText_GetTextObject(textpage, i)
        char = chr(raw_pdf.FPDFText_GetUnicode(textpage, i) or 32)
        if not obj or raw_pdf.FPDFText_IsGenerated(textpage, i) == 1:
            continue
        matrix, edges = raw_pdf.FS_MATRIX(), [c_double() for _ in range(4)]
        if not (raw_pdf.FPDFText_GetMatrix(textpage, i, matrix)
                and raw_pdf.FPDFText_GetCharBox(textpage, i, *map(byref, edges))):
            continue
        key = cast(obj, c_void_p).value
        left, right, bottom, top = (edge.value for edge in edges)
        if key not in groups:
            mode = raw_pdf.FPDFTextObj_GetTextRenderMode(obj)
            rgba = [c_uint() for _ in range(4)]
            paint = raw_pdf.FPDFText_GetStrokeColor if mode == 1 else raw_pdf.FPDFText_GetFillColor
            painted = mode not in (3, 7) and paint(textpage, i, *map(byref, rgba))
            groups[key] = dict(
                text="", box=[left, bottom, right, top], painted=bool(painted), ink=[v.value for v in rgba],
                size=raw_pdf.FPDFText_GetFontSize(textpage, i) * math.hypot(matrix.c, matrix.d) * unit,
                bold=raw_pdf.FPDFText_GetFontWeight(textpage, i) >= 600)
        row = groups[key]
        row["text"] += char
        if char.strip():
            row["box"] = [min(row["box"][0], left), min(row["box"][1], bottom),
                          max(row["box"][2], right), max(row["box"][3], top)]
    for row in groups.values():
        row["text"] = " ".join(row["text"].split())
        if row["text"] and row["painted"] and row["ink"][3]:
            row["box"] = _box(page, size, *row["box"])
            if not _off_page(row["box"], size):
                rows.append(row)
    return rows


def _placement(obj):
    """Concatenate the object's matrix with every form that contains it."""
    matrix = obj.get_matrix()
    while obj.container:
        obj = obj.container
        matrix = matrix.multiply(obj.get_matrix())
    return matrix


def _bounds(obj):
    left, bottom, right, top = obj.get_bounds()
    corners = [(left, bottom), (left, top), (right, bottom), (right, top)]
    while obj.container:
        obj = obj.container
        corners = [obj.get_matrix().on_point(*corner) for corner in corners]
    xs, ys = zip(*corners)
    return min(xs), min(ys), max(xs), max(ys)


def _color(call, obj):
    rgba = [c_uint() for _ in range(4)]
    return [v.value for v in rgba] if call(obj, *map(byref, rgba)) else None


def _objects(page, size, unit):
    images, lines, fills, fonts, broken, count = [], [], [], {}, 0, 0
    for obj in page.get_objects():
        count += 1
        if count > MAX_OBJECTS:
            break
        try:
            box = _box(page, size, *_bounds(obj))
            if _off_page(box, size):
                continue
            if obj.type == raw_pdf.FPDF_PAGEOBJ_IMAGE:
                m = _placement(obj)
                shown = [math.hypot(m.a, m.b) * unit / 72, math.hypot(m.c, m.d) * unit / 72]
                images.append(dict(pixels=obj.get_px_size(), inches=shown, box=box))
            elif obj.type == raw_pdf.FPDF_PAGEOBJ_TEXT:
                if raw_pdf.FPDFTextObj_GetTextRenderMode(obj) not in (3, 7):
                    font = obj.get_font()
                    name = font.get_base_name()  # several fonts can share one name
                    fonts[name] = fonts.get(name, True) and bool(font.is_embedded)
            elif obj.type == raw_pdf.FPDF_PAGEOBJ_PATH:
                fill, stroke, width = c_int(), c_int(), c_float()
                raw_pdf.FPDFPath_GetDrawMode(obj, byref(fill), byref(stroke))
                ink = stroke.value and _color(raw_pdf.FPDFPageObj_GetStrokeColor, obj)
                if ink and ink[3]:
                    raw_pdf.FPDFPageObj_GetStrokeWidth(obj, byref(width))
                    m = _placement(obj)
                    lines.append(dict(width=width.value * math.sqrt(abs(m.a*m.d - m.b*m.c)) * unit,
                                      ink=ink, box=box, outline=bool(fill.value)))
                ink = fill.value and _color(raw_pdf.FPDFPageObj_GetFillColor, obj)
                if ink and ink[3]:
                    fills.append(ink)
        except pdfium.PdfiumError:
            broken += 1
    return images, lines, fills, fonts, broken, count > MAX_OBJECTS


def _patch(pixels, box, margin):
    left, top, right, bottom = box
    return pixels[max(0, top-margin):max(0, bottom+margin+1), max(0, left-margin):max(0, right+margin+1)].reshape(-1, 3)


def _casings(lines):
    """Lines drawn again, narrower and in another ink, over the same path. Outlines of filled shapes count too."""
    places = defaultdict(list)
    for line in lines:
        center = tuple(round((line["box"][i] + line["box"][i+2]) / 12) for i in (0, 1))
        places[center].append(line)
    cased = set()
    for line in lines:
        x, y = (round((line["box"][i] + line["box"][i+2]) / 12) for i in (0, 1))
        near = [o for dx in (-1, 0, 1) for dy in (-1, 0, 1) for o in places.get((x+dx, y+dy), ())]
        slack = 4 + 4 * line["width"]
        if line["outline"] or any(o["width"] < line["width"] and o["ink"] != line["ink"] and all(
                abs(a - b) <= slack for a, b in zip(o["box"], line["box"])) for o in near):
            cased.add(id(line))
    return cased


def _text_contrast(pixels, row):
    """Contrast with the most common color around the letters. None when they are hidden."""
    patch = _patch(pixels, row["box"], 2)
    if not patch.size:
        return None
    ink = np.asarray(row["ink"][:3], float)
    far = patch[np.linalg.norm(patch - ink, axis=1) > 24]
    ground = dominant(far if len(far) > .2 * len(patch) else patch)
    ink = over(ink, row["ink"][3] / 255, ground)
    step = ink - ground
    if (length := step @ step) < 4:
        return 1.0, ink, ground
    if ((patch - ground) @ step / length).max() < .25:
        return None
    return float(contrast(ink, ground)), ink, ground


def _sample(texts, limit=3):
    names = list(dict.fromkeys(t[:40] for t in texts))
    return ", ".join(f"“{t}”" for t in names[:limit]) + (f" and {len(names)-limit} more" if len(names) > limit else "")


def _size_finding(report, where, rows, place, *, unit, serious, moderate):
    small = [row for row in rows if row["size"] < moderate - .05]
    if small:
        low = min(row["size"] for row in small)
        report.finding(
            "text-size", "serious" if low < serious - .05 else "moderate", "legibility_and_label_placement", where,
            f"{len(small)} piece{'s' if len(small) > 1 else ''} of {place} text set below {moderate:g} {unit}",
            f"Smallest is {low:.1f} {unit}. {_sample([r['text'] for r in sorted(small, key=lambda r: r['size'])])}",
            f"Set the text at {moderate:g} {unit} or larger, or drop labels the reader does not need.",
            [row["box"] for row in small])


def _review_images(report, where, shown):
    """Report low resolution and return every printed image's pixels per inch."""
    low, ppis = [], []
    for item in shown:
        item["ppi"] = min(px / inch for px, inch in zip(item["pixels"], item["inches"]))
        ppis.append(item["ppi"])
        if item["ppi"] < LIMITS["image_moderate_ppi"]:
            low.append(item)
    if low:
        worst = min(item["ppi"] for item in low)
        report.finding("image-resolution", "serious" if worst < LIMITS["image_serious_ppi"] else "moderate",
                       "legibility_and_label_placement", where,
                       f"{len(low)} image{'s print' if len(low) > 1 else ' prints'} below "
                       f"{LIMITS['image_moderate_ppi']} pixels per inch",
                       f"Lowest is {worst:.0f} pixels per inch at the printed size.",
                       "Export the image at 300 pixels per inch for this page size.", [i["box"] for i in low])
    return ppis


def _review_text_contrast(report, where, texts):
    weak = defaultdict(list)
    for row in texts:
        ratio, ink, ground = row["contrast"]
        large = row["size"] >= LIMITS["large_text_pt"] or row["bold"] and row["size"] >= 14
        if ratio < (LIMITS["text_contrast_serious"] if large else LIMITS["text_contrast"]) - .005:
            serious = ratio < LIMITS["text_contrast_serious"] and not large
            weak[hex_color(row["ink"][:3]), serious].append((ratio, row, ink, ground))
    for (_, serious), rows in weak.items():
        ratio, row, ink, ground = min(rows, key=lambda r: r[0])
        report.finding("text-contrast", "serious" if serious else "moderate", "legibility_and_label_placement", where,
                       f"Text in {hex_color(row['ink'][:3])} is hard to read against its background",
                       f"Lowest contrast is {ratio:.2f} to 1, {hex_color(ink)} on {hex_color(ground)}. "
                       + _sample([r[1]["text"] for r in rows]),
                       "Darken or lighten the text, or add a halo, to reach 4.5 to 1. "
                       "Large text needs 3 to 1.", [r[1]["box"] for r in rows])


def _review_lines(report, where, pixels, lines):
    thin = [line for line in lines if line["width"] < LIMITS["line_moderate_pt"]]
    if thin:
        report.finding("line-width", "moderate", "symbols_and_legend", where,
                       f"{len(thin)} line{'s are' if len(thin) > 1 else ' is'} thinner than "
                       f"{LIMITS['line_moderate_pt']} pt",
                       f"Thinnest is {min(line['width'] for line in thin):.2f} pt.",
                       "Use at least 0.25 pt so the line survives printing.", [line["box"] for line in thin])
    inks = defaultdict(list)
    cased = _casings(lines)
    for line in lines:
        if id(line) in cased:
            continue
        inks[hex_color(line["ink"][:3])].append(line)
    faint = []
    for group in inks.values():
        sample = group[::max(1, len(group) // 40)]
        ratios = [float(contrast(over(line["ink"][:3], line["ink"][3]/255, ground), ground)) for line in sample
                  if (patch := _patch(pixels, line["box"], 4)).size for ground in (dominant(patch),)]
        if ratios and np.median(ratios) < LIMITS["line_contrast_minor"]:
            faint.append((float(np.median(ratios)), group))
    if faint:
        ratio, _ = min(faint, key=lambda f: f[0])
        report.finding("line-contrast", "minor", "figure_ground", where,
                       "Some lines barely separate from the ground",
                       f"{', '.join(hex_color(g[0]['ink'][:3]) for _, g in faint)}. Lowest contrast is {ratio:.1f} to 1.",
                       "This suits quiet background lines. Strengthen them if the reader needs them.",
                       [line["box"] for _, g in faint for line in g])


def _review_page(report, pdf, raw, index, unit, name):
    page = pdf[index]
    width, height = (edge * unit / 72 for edge in page.get_size())
    dpi = min(200 * unit, math.sqrt(38e6 / (page.get_width() * page.get_height())) * 72)
    image = raster(raw, index, int(dpi))
    pixels = np.asarray(image)
    where = report.picture(name, image, simulate=index == 0)
    texts = _texts(page, image.size, unit)
    images, lines, fills, fonts, broken, truncated = _objects(page, image.size, unit)
    label = f"Page {index+1}"
    if broken or truncated:
        report.skip(f"{label}: " + ("only the first 200,000 drawing objects were read" if truncated else
                                    f"{broken} drawing objects could not be read"))

    shown = [i for i in images if min(i["inches"]) >= .5 and min(i["pixels"]) > 2]
    flat = not texts and any(i["inches"][0] * i["inches"][1] > .8 * width * height for i in shown)
    for row in texts:
        row["contrast"] = _text_contrast(pixels, row)
    seen = [row for row in texts if row["contrast"]]
    if len(seen) < len(texts):
        report.skip(f"{label}: size and contrast of text that is covered, clipped or too fine to sample, {len(texts) - len(seen)} in all")
    _size_finding(report, where, seen, "printed", unit="pt",
                  serious=LIMITS["text_serious_pt"], moderate=LIMITS["text_moderate_pt"])
    if not texts:
        report.skip(f"{label}: no readable text in the file, so text size and text contrast were not measured. "
                    "The words may be part of a picture or converted to outlines")
    missing = sorted(font or "unnamed font" for font, embedded in fonts.items() if not embedded)
    if missing:
        report.finding("fonts", "serious", "typography_composition_marginalia", where,
                       "Fonts are not embedded in the PDF", ", ".join(missing),
                       "Export again with every font embedded. A printer may substitute another typeface.", [])

    ppis = _review_images(report, where, shown)
    _review_text_contrast(report, where, seen)
    _review_lines(report, where, pixels, lines)
    for kind, colors in (("Line", Counter(hex_color(line["ink"][:3]) for line in lines)),
                         ("Area", Counter(hex_color(ink[:3]) for ink in fills))):
        vision_findings(report, where, kind, [color for color, _ in colors.most_common(12)])
    return dict(page=index+1, width_in=round(width, 3), height_in=round(height, 3), text_objects=len(texts),
                smallest_text_pt=round(min((r["size"] for r in seen), default=0), 2) or None,
                fonts=fonts, images=len(images), lowest_image_ppi=round(min(ppis)) if ppis else None,
                lines=len(lines), flat=flat)


def vision_findings(report, where, kind, colors):
    pairs = confusable(colors)
    if pairs:
        report.finding("color-vision", "moderate", "accessibility_and_audience_fit", where,
                       f"{kind} colors that some readers cannot tell apart",
                       "; ".join(f"{a} and {b} with {'reduced red' if k == 'protan' else 'reduced green'} sensitivity "
                                 f"(difference {before:.0f} falls to {after:.0f})" for a, b, k, before, after in pairs[:4]),
                       "Add a second cue such as a dash, label or symbol, or change the lightness of one color.", [])


def _page_size(report, where, label, actual, size):
    if size is None:
        report.skip(f"{label}: whether {actual[0]:.2f} by {actual[1]:.2f} inches is the intended size. "
                    "Name it with --size")
        return
    slack = LIMITS["page_size_tolerance_pt"] / 72
    if any(all(abs(a - b) <= slack for a, b in zip(actual, want)) for want in (size, size[::-1])):
        return
    report.finding("page-size", "serious", "typography_composition_marginalia", where,
                   "The page is not the intended print size",
                   f"It measures {actual[0]:.2f} by {actual[1]:.2f} inches. "
                   f"The intended size is {size[0]:g} by {size[1]:g} inches.",
                   "Export at the intended size. Scaling to fit changes the map scale and every text size.", [])


def review_pdf(report, raw, size):
    try:
        reader = PdfReader(BytesIO(raw))
        if reader.is_encrypted:
            raise ValueError("The PDF is encrypted. Save an unlocked copy first")
        boxes = [(tuple(float(v) for v in (p.trimbox.width, p.trimbox.height)), float(p.user_unit),
                  "/TrimBox" in p, int(p.rotation)) for p in reader.pages[:MAX_PAGES]]
        total = len(reader.pages)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("The PDF could not be read") from error
    facts = []
    with PDFIUM_LOCK:
        try:
            pdf = pdfium.PdfDocument(raw)
        except pdfium.PdfiumError as error:
            raise ValueError("The PDF could not be read") from error
        with pdf:
            if len(pdf) != total or not total:
                raise ValueError("The PDF has no readable pages")
            for index, (trim, unit, trimmed, rotation) in enumerate(boxes):
                name = f"page-{index+1}"
                try:
                    facts.append(_review_page(report, pdf, raw, index, unit, name))
                except (pdfium.PdfiumError, ValueError) as error:
                    report.skip(f"Page {index+1}: {error}, so nothing on it was measured")
                    continue
                actual = [edge * unit / 72 for edge in (trim[::-1] if rotation % 180 else trim)]
                _page_size(report, dict(image=f"{name}.png", label=f"Page {index+1}"), f"Page {index+1}", actual, size)
                if not trimmed:
                    report.skip(f"Page {index+1}: bleed. The PDF does not mark a trim edge")
    if total > MAX_PAGES:
        report.skip(f"Pages {MAX_PAGES+1} to {total}. One review covers {MAX_PAGES} pages")
    if any(f["flat"] for f in facts):
        report.skip("Labels and lines inside flat pictures. Only resolution was measured there")
    return dict(pages=facts)


def review_image(report, raw, size):
    if size is None:
        raise ValueError("A flat image needs its intended print size. Add --size, for example 11x17in")
    limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None
    try:
        with Image.open(BytesIO(raw)) as image:
            width, height = image.size
            if width * height > MAX_PIXELS:
                raise ValueError("The image has more than 400 million pixels")
            image.draft("RGB", (4000, 4000))
            image.thumbnail((4000, 4000))
            if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
                image = image.convert("RGBA")
                image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
            image = image.convert("RGB")
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("The image could not be read") from error
    finally:
        Image.MAX_IMAGE_PIXELS = limit
    where = report.picture("image", image, simulate=True)
    if (width > height) != (size[0] > size[1]):
        size = size[::-1]
    ppi = min(width / size[0], height / size[1])
    if abs(width / height / (size[0] / size[1]) - 1) > .02:
        report.finding("page-size", "serious", "typography_composition_marginalia", where,
                       "The image does not match the shape of the intended page",
                       f"{width} by {height} pixels against {size[0]:g} by {size[1]:g} inches.",
                       "Export at the intended proportions so nothing is cropped or stretched.", [])
    if ppi < LIMITS["image_moderate_ppi"]:
        report.finding("image-resolution", "serious" if ppi < LIMITS["image_serious_ppi"] else "moderate",
                       "legibility_and_label_placement", where,
                       f"The image prints below {LIMITS['image_moderate_ppi']} pixels per inch",
                       f"{width} by {height} pixels gives {ppi:.0f} pixels per inch at {size[0]:g} by {size[1]:g} inches.",
                       "Export at 300 pixels per inch for this size, or print it smaller.", [])
    gray = np.asarray(image.convert("L"))
    dark, light = np.percentile(gray, (.5, 99.5))
    spread = float(contrast([light] * 3, [dark] * 3))
    if spread < 3:
        report.finding("overall-contrast", "moderate", "figure_ground", where,
                       "The whole image has little contrast",
                       f"An estimate from the darkest and lightest areas is {spread:.1f} to 1.",
                       "Darken the text and main features, or lighten the ground.", [])
    report.skip("Text size, text contrast, fonts and line widths. A flat image does not keep them")
    return dict(width_px=width, height_px=height, ppi=round(ppi), contrast_estimate=round(spread, 1))
