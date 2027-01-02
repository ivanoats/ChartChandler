"""Judge what the browser recorded about a web map. The capture script only collects."""
from collections import defaultdict
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

import numpy as np
from PIL import Image

from ..workspace import require_web_workspace
from .color import VISION, contrast, hex_color, over
from .document import _sample, vision_findings

LIMITS = {
    "text_serious_px": 9, "text_moderate_px": 12, "map_text_moderate_px": 11,
    "text_contrast": 4.5, "text_contrast_serious": 3, "large_text_px": 24, "halo_px": 1,
}
SCALE = 2  # device pixels per CSS pixel in every screenshot


def address(text):
    url = urlsplit(text)
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
        raise ValueError("Name an http or https address without a user name or password in it")
    return text


def parse_color(text):
    """Computed colors as 0 to 255 channels and alpha. None for a form this does not read."""
    text = (text or "").strip().lower()
    if re.fullmatch(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", text):
        digits = text[1:] if len(text) > 5 else "".join(c * 2 for c in text[1:])
        values = list(bytes.fromhex(digits))
        return values[:3], (values[3] / 255 if len(values) == 4 else 1.0)
    if match := re.fullmatch(r"rgba?\(([^)]+)\)", text):
        values = [float(v) for v in re.findall(r"[-\d.e]+", match[1])]
        if len(values) in (3, 4):
            return values[:3], (values[3] if len(values) == 4 else 1.0)
    return ([0, 0, 0], 1.0) if text == "black" else ([255, 255, 255], 1.0) if text == "white" else None


def _crop(pixels, box):
    left, top, right, bottom = (int(round(v * SCALE)) for v in box)
    return pixels[max(0, top):max(0, bottom), max(0, left):max(0, right)].reshape(-1, 3)


def _worst(ink, alpha, ground):
    """Contrast a quarter of the ground falls below, so one dark pixel cannot decide."""
    return float(np.percentile(contrast(over(ink, alpha, ground), ground), 25))


def _label_box(row):
    xs, ys = zip(*row["points"])
    # A point label can sit on any side of its anchor.
    reach = row["size"] * (1 if row["line"] else max(1.5, .6 * len(row["text"])))
    return [min(xs) - reach, min(ys) - row["size"] * 2, max(xs) + reach, max(ys) + row["size"] * 2]


def _label_ground(row, shot, ground):
    """Ground pixels that one map label covers, found by hiding every label. Tightens its box to the letters."""
    left, top, right, bottom = (max(0, int(round(v * SCALE))) for v in row["box"])
    under = ground[top:bottom, left:right]
    seen = shot[top:bottom, left:right].astype(float)
    changed = np.abs(seen - under).sum(2) > 24
    if color := parse_color(row["color"]):
        # A neighbor's letters in another color can share the box. Keep those that moved toward this label's ink.
        ink = over(color[0], color[1] * row["opacity"], under)
        changed &= ((seen - ink) ** 2).sum(2) < ((seen - under) ** 2).sum(2)
    if changed.sum() < 12:
        return under[:0].reshape(-1, 3)
    ys, xs = np.nonzero(changed)
    row["box"] = [v / SCALE for v in (left+xs.min(), top+ys.min(), left+xs.max(), top+ys.max())]
    return under[changed]


def _behind(row, pixels):
    """What the letters touch: their halo, as far as it is opaque, over the ground."""
    halo = parse_color(row["halo"])
    if not halo or row["haloWidth"] < LIMITS["halo_px"]:
        return pixels
    alpha = halo[1] * row["opacity"] * row.get("haloOpacity", 1)
    return over(halo[0], alpha, pixels) if pixels.size or alpha < 1 else np.asarray([halo[0]], float)


def _rivals(row, rows):
    """Whether another layer's labels in nearly the same color share the area searched for this one."""
    ink = parse_color(row["color"])
    return any(other["at"] != row["at"] and (near := parse_color(other["color"]))
               and np.linalg.norm(np.subtract(ink[0], near[0])) < 48
               and all(a < b for a, b in zip((*row["search"][:2], *other["search"][:2]), (*other["search"][2:], *row["search"][2:])))
               for other in rows if "search" in other)


class _Merge:
    """One finding for a fault that shows in several views, placed on the worst of them."""

    def __init__(self):
        self.rows = defaultdict(list)

    def add(self, key, badness, view, row):
        self.rows[key].append((badness, view, row))

    def each(self):
        for key, rows in self.rows.items():
            worst = max(rows, key=lambda r: r[0])
            yield (key, worst[0], worst[1], [r[2] for r in rows if r[1] is worst[1]],
                   [r[2] for r in rows], list(dict.fromkeys(r[1]["label"] for r in rows)))


def _in(views):
    return " Seen in " + "; ".join(views) + "." if len(views) > 1 else ""


def _review_text(report, folder, views):
    sizes, weak, unread = _Merge(), _Merge(), defaultdict(int)
    for view in views:
        with Image.open(folder / view["image"]) as image, Image.open(folder / view["ground"]) as under:
            shot, ground = np.asarray(image.convert("RGB")), np.asarray(under.convert("RGB"))
        rows = [dict(row, place="page") for row in view["texts"] if not row["disabled"] and not row["fixed"]]
        for row in (view["map"] or {}).get("labels", ()):
            if row.get("box"):  # the library said where it drew the letters
                box = [row["box"][0] - 3, row["box"][1] - 3, row["box"][2] + 3, row["box"][3] + 3]
                rows.append(dict(row, place="map", at="the map's own labels", box=box, search=box, letters=row["box"]))
            elif row["points"]:
                box = _label_box(row)
                rows.append(dict(row, place="map", at=f"layer {row['layer']}", box=box, search=box))
            else:
                unread["map labels whose position could not be read"] += 1
        for row in rows:
            page = row["place"] == "page"
            color = parse_color(row["color"])
            if page and color and color[1] * row["opacity"] * row["inkOpacity"] <= 0 and not (
                    row["shadow"] or row["cutout"] or row["halo"]):
                continue  # nothing is painted
            if (own := row.get("letters")) and (_crop(shot, own) == _crop(ground, own)).all():
                unread["map labels whose letters could not be isolated"] += 1  # drawn, then cut away by its layer's limits
                continue
            pixels = _crop(ground, row["box"]) if page else _label_ground(row, shot, ground)
            floor = LIMITS["text_moderate_px" if page else "map_text_moderate_px"]
            if row["size"] < floor - .05:
                sizes.add((row["place"], view["size"]), -row["size"], view, row)
            if color is None or row.get("shadow") or row.get("cutout"):
                unread["text with a shadow, outline, background fill or unusual color format"] += 1
                continue
            if row.get("grouped"):
                unread["text that a page style fades or recolors together with its background"] += 1
                continue
            ink, alpha = color[0], color[1] * row["opacity"] * row.get("inkOpacity", 1)
            pixels = _behind(row, pixels)
            if not pixels.size or alpha <= 0:
                unread["map labels whose letters could not be isolated"] += 1
                continue
            ratio = _worst(ink, alpha, pixels)
            large = row["size"] >= LIMITS["large_text_px"] or row.get("weight", 400) >= 700 and row["size"] >= 18.5
            if ratio < (LIMITS["text_contrast_serious"] if large else LIMITS["text_contrast"]) - .005:
                if not page and _rivals(row, rows):
                    unread["map labels too close to others of the same color"] += 1
                    continue
                serious = ratio < LIMITS["text_contrast_serious"] and not large
                row = dict(row, ground=hex_color(np.median(pixels, 0)), ink=hex_color(ink))
                weak.add((row["at"], row["ink"], serious), -ratio, view, row)
    for (place, size), low, view, here, rows, seen in sizes.each():
        serious = -low < LIMITS["text_serious_px"] - .05
        floor = LIMITS["text_moderate_px" if place == "page" else "map_text_moderate_px"]
        report.finding("text-size", "serious" if serious else "moderate", "legibility_and_label_placement", view["where"],
                       f"{'Page' if place == 'page' else 'Map'} text is below {floor} px on a {size} screen",
                       f"Smallest is {-low:.1f} px. {_sample([r['text'] for r in sorted(rows, key=lambda r: r['size'])])}."
                       + _in(seen),
                       f"Set it at {floor} px or larger at this zoom, or show fewer labels.", _boxes(here))
    for (at, ink, serious), low, view, here, rows, seen in weak.each():
        worst = min(here, key=lambda r: r["ground"] == r["ink"])
        report.finding("text-contrast", "serious" if serious else "moderate", "legibility_and_label_placement", view["where"],
                       f"Text in {at} is hard to read against its background",
                       f"Lowest contrast is {-low:.2f} to 1, {ink} on about {worst['ground']}. "
                       f"{_sample([r['text'] for r in rows])}." + _in(seen),
                       "Change the text color or add a solid halo to reach 4.5 to 1. Large text needs 3 to 1.",
                       _boxes(here))
    for what, count in unread.items():
        report.skip(f"Contrast of {count} pieces of {what}, counted across all views")


def _boxes(rows):
    return [[v * SCALE for v in row["box"]] for row in rows]


def _review_credit(report, views):
    start = views[0]
    declared, lost = [], []
    for view in views:
        asked = list(dict.fromkeys((view["map"] or {}).get("credits", ())))  # layers can come and go with zoom
        declared += asked
        words = " ".join(f"{view['credit']} {view['body']}".split()).lower()
        lost += [(view, credit) for credit in asked if " ".join(credit.split()).lower() not in words]
    if lost:
        report.finding("attribution", "serious", "typography_composition_marginalia", lost[0][0]["where"],
                       "A data credit the map's own sources ask for is not shown",
                       _sample([credit for _, credit in lost]) + "." + _in(list(dict.fromkeys(v["label"] for v, _ in lost))),
                       "Turn the attribution control back on, or print the credit near the map.", [])
    elif declared:
        return
    elif not start["credit"]:
        report.finding("attribution", "moderate", "typography_composition_marginalia", start["where"],
                       "No visible credit for the map or its data", "Searched the page text and the usual map controls.",
                       "Name the data source near the map. Many licenses require it.", [])
    elif gone := [v for v in views if v["size"] == "phone" and not v["credit"]]:
        report.finding("attribution", "moderate", "typography_composition_marginalia", gone[0]["where"],
                       "The data credit disappears on a phone", "It is visible on the desktop page.",
                       "Keep the credit, or a button that opens it, on small screens.", [])


def _review_keyboard(report, data, start):
    keys = data.get("keyboard")
    if not keys:
        report.skip("Keyboard access")
        return
    if data["library"] in ("unknown", "none") and not keys["zoom"]:
        # It may be a still picture, which needs no keyboard handling.
        report.skip("Whether the map works from the keyboard. This review does not recognize how it was built")
    elif not (keys["finished"] or keys["changed"] or keys["zoom"]):
        report.skip(f"Whether the map works from the keyboard. The page has more than {len(keys['stops'])} controls to step through")
    elif not keys["map"] and not keys["zoom"]:
        report.finding("keyboard", "serious", "accessibility_and_audience_fit", start["where"],
                       "The map cannot be reached from the keyboard",
                       f"Pressing Tab reached {len(keys['stops'])} controls and none belong to the map.",
                       "Leave the map focusable, or give it zoom buttons that take focus.", [])
    elif not keys["changed"] and not keys["zoom"]:
        report.finding("keyboard", "serious", "accessibility_and_audience_fit", start["where"],
                       "The map cannot be moved or zoomed from the keyboard",
                       "It takes focus, but plus, minus and the arrow keys change nothing.",
                       "Turn keyboard handling back on, or add zoom buttons.", [])


def _review_controls(report, views):
    """Each view adds only the controls that no earlier view showed, such as a menu that exists on phones alone."""
    for key, problem, remedy in (
            ("markers", "clickable marker{s} cannot be reached from the keyboard",
             "Use a button for each marker, or list the same places beside the map."),
            ("unnamed", "control{s} without a name for screen readers", "Give each one a text label or aria-label.")):
        seen = set()
        for view in views:
            if rows := [row for row in view[key] if row["at"] not in seen]:
                seen.update(row["at"] for row in rows)
                report.finding("keyboard" if key == "markers" else "names", "moderate", "accessibility_and_audience_fit",
                               view["where"], f"{len(rows)} " + problem.format(s="s" if len(rows) > 1 else ""),
                               ", ".join(dict.fromkeys(r["at"] for r in rows)), remedy, _boxes(rows))


def _review_errors(report, data, start):
    for kind, severity, problem in (("exception", "serious", "The page's code stops with an error"),
                                    ("console", "moderate", "The browser console reports errors")):
        rows = list(dict.fromkeys(e["text"] + (f" ({e['url']})" if e["url"] else "")
                                  for e in data["errors"] if e["kind"] == kind))
        if rows:
            report.finding("errors", severity, "accessibility_and_audience_fit", start["where"], problem,
                           "; ".join(rows[:5]) + (f"; and {len(rows)-5} more" if len(rows) > 5 else ""),
                           "Fix the error, then review again. Part of the map may be missing.", [])


def review_page(report, url, folder: Path):
    require_web_workspace()
    script = Path(__file__).with_name("capture.mjs")
    try:
        done = subprocess.run(["node", str(script), address(url), str(folder)], timeout=420, capture_output=True,
                              check=False, text=True, env=dict(os.environ))
        data = json.loads((folder / "capture.json").read_bytes())
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise ValueError("The browser could not start. Install the pnpm packages and Chromium first") from error
    (folder / "capture.json").unlink()
    if done.returncode or data.get("failure") or not data["views"]:
        raise ValueError(data.get("failure") or "The browser could not open that address")
    views = data["views"]
    offered = False
    starts = {v["size"]: v for v in views if v["name"] == v["size"] + "-start"}
    for view in [v for v in views if v["dark"]]:
        light = starts[view["size"]]
        with Image.open(folder / view["image"]) as a, Image.open(folder / light["image"]) as b:
            gap = np.abs(np.asarray(a.convert("RGB"), int) - np.asarray(b.convert("RGB"), int)).sum(2)
        if (gap > 60).mean() > .02:
            offered = True
        else:
            views.remove(view)
            for key in ("image", "ground"):
                (folder / view[key]).unlink()
    for view in views:
        level = f"zoom {view['zoom']:.1f}" if view["zoom"] is not None else view["name"].split("-")[1]
        view["label"] = f"{view['size']}{' dark mode' if view['dark'] else ''}, {level}"
        view["where"] = report.adopt(view["image"], view["label"])
    start = views[0]
    with Image.open(folder / start["image"]) as image:
        report.simulate("desktop", image.convert("RGB"))

    _review_text(report, folder, views)
    _review_credit(report, views)
    _review_keyboard(report, data, start)
    _review_controls(report, views)
    _review_errors(report, data, start)
    measured = set()
    for view in [start] + [v for v in views if v["dark"]][:1]:
        for kind, label in (("line", "Line"), ("circle", "Point"), ("ring", "Point outline"), ("fill", "Area")):
            colors = [c for m in (view["map"] or {}).get("marks", ()) if m["type"] == kind and (c := parse_color(m["color"]))]
            colors = tuple(sorted({hex_color(c[0]) for c in colors}))[:12]
            if (label, colors) not in measured:
                measured.add((label, colors))
                vision_findings(report, view["where"], label, colors)

    if any((v["map"] or {}).get("recolored") for v in views):
        report.skip("Line, point and area colors on the map. A page style fades or recolors the whole map")
    if any((v["map"] or {}).get("lit") for v in views):
        report.skip("Line, point and area colors on the map. Its lighting changes the colors its style names")
    clear = sorted({i for v in views for i in (v["map"] or {}).get("clear", ())})
    if clear:
        report.skip("Colors of partly transparent layers, which mix with what is under them: " + ", ".join(clear[:10]))
    if data["map"]:
        unread = sorted({i for v in views for i in (v["map"] or {}).get("unread", ())})
        if unread:
            report.skip("Labels and colors inside pictures, imported styles or layers this review cannot read: " + ", ".join(unread[:10]))
    else:
        report.skip({"none": "The page shows no map this review recognizes"}.get(
            data["library"], f"Labels inside pictures, and map colors. The map library is {data['library']} and its style could not be read"))
    if any(row["fixed"] for v in views for row in v["texts"]):
        report.skip("Size and contrast of Google's own buttons and credit, which the page may not restyle")
    if data.get("fixed"):
        report.skip("Other zoom levels. No zoom button was found")
    if not offered:
        report.skip("Dark mode. The page looks the same when the browser asks for dark. A switch on the page was not tried")
    else:
        report.skip("Dark mode at other zoom levels")
    if any(v["frames"] for v in views):
        report.skip("Text and controls inside embedded frames")
    if any(v["truncated"] or (v["map"] or {}).get("truncated") for v in views):
        report.skip("Text after the first 1,500 pieces on the page or 800 labels on the map, in one view")
    if generated := sum(v.get("generated", 0) for v in views):
        report.skip(f"Size and contrast of {generated} pieces of text that page styles add before or after other content, "
                    "counted across all views")
    if data["blocked"]:
        report.skip(f"{data['blocked']} requests that would have sent data from the page. They were held back, "
                    "which may hide a feature")
    for note in dict.fromkeys(data["notes"]):
        report.skip(note)
    report.skip("Popups, menus and anything else that appears only after a click")
    for view in views:
        (folder / view["ground"]).unlink()
    return dict(final_address=data["final"], page_sha256=data["sha256"], browser="Chromium " + data["browser"],
                library=data["library"],
                style_sha256=(data["map"] or {}).get("styleSha256"), hosts=sorted(data["hosts"]),
                views=[v["label"] for v in views], dark_mode=offered, keyboard_stops=data["keyboard"]["stops"])


__all__ = ["LIMITS", "VISION", "address", "review_page"]
