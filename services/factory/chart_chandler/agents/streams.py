"""Advisory measurements on standard atlas proofs, separate from acceptance QA."""
import json
from math import dist

import pdfplumber
from PIL import Image
from shapely import get_parts, union_all
from shapely.geometry import LineString, Point, box


def _sheet(page, image, palette, expected_labels, names=None, choice=None):
    # Measure the PDF paint geometry and the corresponding rendered crossing
    # pixels. A backed label can obscure a line even if the vector still exists.
    rgb = {key: tuple(bytes.fromhex(value[1:])) for key, value in palette.items()}

    def paths(kind, width):
        color = tuple(c/255 for c in rgb[kind])
        return union_all([LineString(path["pts"]) for path in page.curves + page.lines
                          if path["stroke"] and path["linewidth"] == width
                          and dist(path["stroking_color"], color) < .001
                          and 91.99 <= path["top"] and path["bottom"] <= 560.01])

    streams = paths("stream", 1.1)
    trail = paths("route", 2.5)
    masks = [box(r["x0"], r["top"], r["x1"], r["bottom"]) for r in page.rects
             if r["fill"] and 92 <= r["top"] and r["bottom"] <= 560 and 12 < r["height"] < 25]
    stops = [Point(c["x0"]+4, c["top"]+4) for c in page.curves if c["fill"]
             and 92 <= c["top"] and c["bottom"] <= 560
             and abs(c["width"]-8) < .01 and abs(c["height"]-8) < .01]
    if (len(masks) != expected_labels or len(stops) != expected_labels
            or page.width != 450 or page.height != 666 or streams.is_empty or trail.is_empty):
        raise ValueError("Cannot measure this stream proof")
    crossings = []
    points = get_parts(streams.intersection(trail))
    if any(point.geom_type != "Point" for point in points):
        raise ValueError("Ambiguous stream crossing")
    if names:
        points = sorted(points, key=lambda p: p.x)
    for point in points:
        x, y = int(point.x * image.width/page.width), int(point.y * image.height/page.height)
        color = image.getpixel((x, y))[:3]
        # A long stretch close to the trail signals a shallow encounter. At
        # a perpendicular crossing only ~5 pt of stream lies within 2.5 pt.
        local = streams.intersection(point.buffer(8))
        close = local.intersection(trail.buffer(2.5)).length
        crossings.append(dict(pixel=[x, y], near_stop=any(s.distance(point) <= 4 for s in stops),
                              shallow=close > 8, close_pt=round(close, 2),
                              stream_ink=dist(color, rgb["stream"]) <= 16))
    data = dict(sheet=page.page_number, crossings=crossings,
                labels_over_stream=sum(mask.intersects(streams) for mask in masks),
                covered_mm=round(streams.intersection(union_all(masks)).length * 25.4/72, 3))
    if names:
        from .insets import inspect
        inspect(page, data, points, trail, streams, stops, names, choice)
    return data


def measure(art, proposal, insets=None):
    design = proposal["design"]
    results = []
    if insets is not None:
        features = json.loads((art / "atlas.json").read_bytes())["features"]
        names = {f["id"]: f["name"] for f in features if f["kind"] == "stop"}
    with pdfplumber.open(art / "atlas.pdf") as pdf:
        for page, planned in zip(pdf.pages, design["pages"], strict=True):
            with Image.open(art / f"page-{page.page_number:02}.png") as image:
                labels = [names[k] for k in planned["stops"]] if insets is not None else None
                results.append(_sheet(page, image, design["palette"], len(planned["stops"]), labels,
                                      (insets or {}).get(str(page.page_number))))
    return results


def actions(measures, findings, available, placement):
    """Only measured issues on a sheet with a concern qualify. Never downgrade rings."""
    flagged = {f["sheet"] for f in findings if f["verdict"] == "concern"}
    allowed = set()
    for m in measures:
        if m["sheet"] not in flagged:
            continue
        if placement == "stream_rings":
            if any(c["near_stop"] or c["shallow"] for c in m["crossings"]):
                allowed.add("crossing_clearance")
            continue
        if placement == "crossing_clearance":
            continue
        if m["labels_over_stream"]:
            allowed.update(("stream_labels", "stream_rings"))
        if any(not c["stream_ink"] for c in m["crossings"]):
            allowed.add("stream_rings")
    return [a for a in available if a in allowed]
