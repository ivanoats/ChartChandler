"""A6 measurements of verified print candidates for the private diversity report."""
from math import dist

from . import atlas


def _centre(mark):
    x0, y0, x1, y1 = mark["box"]
    return (x0+x1)/2, (y0+y1)/2


def _page(sheet, control, spec_id):
    # Reverse the exact offset used during PDF inspection only for the frame.
    left, top = sheet["origin"]
    width, height = sheet["media"]
    context = f"{spec_id}, page {sheet['page']}"
    atlas.require(len(sheet["frame"]) == 4, f"{context}: missing measured frame")
    x0, y0, x1, y1 = sheet["frame"]
    atlas.require(x1 > x0 and y1 > y0, f"{context}: invalid measured frame")
    frame = [(left+x0)/width, (top+y0)/height, (left+x1)/width, (top+y1)/height]

    def relative(point, stop, role):
        x, y = point
        values = ((x-x0)/(x1-x0), (y-y0)/(y1-y0))
        # Absorb floating point noise only. The independent geometry and
        # placement checks still receive the unmodified measurements.
        atlas.require(all(-1e-9 <= v <= 1+1e-9 for v in values),
                      f"{context}, stop {stop}: {role} centre outside frame {values}")
        return [min(1., max(0., v)) for v in values]

    centres = [_centre(symbol) for symbol in sheet["symbols"]]
    labels, symbols = {}, {}
    for key, (name, anchor) in sorted(control["stops"].items()):
        names = [label for label in sheet["labels"] if label["name"] == name]
        matches = [xy for xy in centres if dist(anchor, xy) <= .10]
        atlas.require(len(names) == 1, f"{context}, stop {key}: expected one label for {name}, found {len(names)}")
        atlas.require(len(matches) == 1, f"{context}, stop {key}: expected one symbol at anchor, found {len(matches)}")
        labels[key] = relative(_centre(names[0]), key, "label")
        symbols[key] = relative(matches[0], key, "symbol")
    answers = control.get("request", {}).get("answers", {})
    return dict(frame=frame, labels=labels, symbols=symbols, shape=answers.get("symbols", "round"))


def measure(spec, art, source):
    """Read the bound final PDF. Inks and symbols include print-specific overrides."""
    atlas.require(spec["medium"] == "print", "Expected a print atlas")
    atlas.delivery(spec, art)
    atlas.boxes(art, spec)
    controls = atlas.controls(spec, art, source)
    sheets = atlas.layout(spec, art, len(controls))
    # Extract first so a bad match identifies the exact spec, sheet and stop.
    pages = [_page(sheet, control, spec["id"]) for sheet, control in zip(sheets, controls, strict=True)]
    # The independent controls validate the role table against the request,
    # including alternative inks. Layout and check_marks check the painted
    # backgrounds, symbol paths, labels and layers against that table.
    palette = spec["style"]["palette"]
    atlas.check_marks(sheets, controls, palette)
    return dict(palette=dict(palette), pages=pages)
