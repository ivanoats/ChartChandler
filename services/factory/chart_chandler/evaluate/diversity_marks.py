"""A6 measurements of verified print candidates for the private diversity report."""
from math import dist

from . import atlas, pdf
from .compositions import placement


def _centre(mark):
    x0, y0, x1, y1 = mark["box"]
    return (x0+x1)/2, (y0+y1)/2


def _page(sheet, control, media):
    # atlas.layout subtracts the registration origin from every observed
    # box, including the frame. Restore it only for the frame on the page.
    _, _, width, height = control["frame"]
    left = 63 if sheet["page"] % 2 else 36
    top = placement(sheet.get("composition"), width, height).top
    x0, y0, x1, y1 = sheet["frame"]
    frame = [(left+x0)/media.width, (top+y0)/media.height,
             (left+x1)/media.width, (top+y1)/media.height]

    def relative(point):
        x, y = point
        return [(x-x0)/(x1-x0), (y-y0)/(y1-y0)]

    # check_marks enforces a bijection by source name and projected
    # anchor. Preserve the actual symbol centres, not the control points.
    names = {label["name"]: _centre(label) for label in sheet["labels"]}
    centres = [_centre(symbol) for symbol in sheet["symbols"]]
    labels, symbols = {}, {}
    for key, (name, anchor) in sorted(control["stops"].items()):
        centre, = [xy for xy in centres if dist(anchor, xy) <= .10]
        labels[key] = relative(names[name])
        symbols[key] = relative(centre)
    answers = control.get("request", {}).get("answers", {})
    return dict(frame=frame, labels=labels, symbols=symbols, shape=answers.get("symbols", "round"))


def measure(spec, art, source):
    """Read the bound final PDF. Inks and symbols include print-specific overrides."""
    atlas.require(spec["medium"] == "print", "Expected a print atlas")
    atlas.delivery(spec, art)
    atlas.boxes(art, spec)
    controls = atlas.controls(spec, art, source)
    sheets = atlas.layout(spec, art, len(controls))
    # The independent controls validate the role table against the request,
    # including alternative inks. Layout and check_marks check the painted
    # backgrounds, symbol paths, labels and layers against that table.
    palette = spec["style"]["palette"]
    atlas.check_marks(sheets, controls, palette)
    with pdf.open(atlas.local(art, "atlas.pdf")) as doc:
        pages = [_page(sheet, control, page.mediabox)
                 for sheet, control, page in zip(sheets, controls, doc, strict=True)]
    return dict(palette=dict(palette), pages=pages)
