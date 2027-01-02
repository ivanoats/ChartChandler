"""Compare proposed print treatments on one sheet, without drawing a candidate."""
from io import BytesIO
from types import SimpleNamespace

from pypdf import PdfWriter, Transformation
from pypdf.generic import DecodedStreamObject, NameObject
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from ..atlas import Label
from .press import Font, _Page, _resources, font_names

_PAPER = (792, 612)
_WIDTH = 230
_INK = "#173B39"
_MUTED = "#435F5D"
_RULE = "#BCCDC8"


def _specimen(spec):
    """Same invented marks for every column, at actual size, using the press painter."""
    binding = spec["reviewed_proposal"]
    answers = binding["answers"]
    if answers.get("pipeline") != "press":
        raise ValueError("Expected a press print design")
    edition = answers["edition"]
    fonts = {role: Font(name) for role, name in font_names(edition).items()}
    size = binding["label_pt"]
    width = fonts["Strong"].text_length("Sample stop", size)
    # Press uses a canonical plate to set up coordinates. Reset its frame
    # to the sample size before painting, so no map or geographic input is needed.
    paths = [
        ("woodland", [(0, 0), (101, 0), (78, 17), (73, 39), (49, 62), (0, 70)]),
        ("water", [(173, 0), (230, 0), (230, 24), (213, 19), (194, 28), (180, 24)]),
        ("stream", [(201, 20), (173, 37), (165, 61), (145, 70), (132, 86), (112, 108)]),
        ("road", [(12, 0), (40, 44), (33, 69), (44, 108)]),
        ("route", [(0, 94), (53, 85), (70, 63), (134, 62), (176, 76), (212, 67), (230, 46)]),
    ]
    for i in range(0, 48, 8):
        paths.insert(1, ("contour", [(0, 14+i), (32, 11+i), (58, 24+i), (85, 30+i), (130+i, 0)]))
    plate = SimpleNamespace(
        frame=(342, 468), tree_origin=(7, 6), hatch=binding["hatch"], phase=0,
        paths=paths, trail_phase={(0, 94): 0}, contour_phase={(0, 14+i): 0 for i in range(0, 48, 8)},
        stops=[{"id": "sample", "point": (70, 63), "name": "Sample stop"}],
        labels={"sample": Label(75, 47, width, size=size)})
    painter = _Page(plate, fonts, spec["style"]["palette"], edition, answers["composition"],
                    answers["symbols"], 1)
    painter.left, painter.base = 0, 108
    painter.w, painter.h = _WIDTH, 108
    painter.map()
    page = PdfWriter().add_blank_page(_WIDTH, 108)
    page[NameObject("/Resources")] = _resources(fonts)
    stream = DecodedStreamObject()
    stream.set_data("\n".join(painter.ops).encode("ascii"))
    page.replace_contents(stream)
    return page


def _text(c, x, y, text, size=10, font="Helvetica", color=_INK, *, right=False):
    c.setFont(font, size)
    c.setFillColor(HexColor(color))
    draw = c.drawRightString if right else c.drawString
    draw(x, _PAPER[1]-y, text)


def _copy(c, x, y, message, width, lines):
    # Long briefs stay verbatim in the accompanying MapSpec. Never run markup.
    words = " ".join(message.split())
    try:
        words.encode("cp1252")
    except UnicodeEncodeError:
        words = "See the full text in the accompanying MapSpec."
    for line in range(lines):
        if stringWidth(words, "Helvetica", 10) <= width:
            _text(c, x, y+13*line, words)
            return
        suffix = "..." if line == lines-1 else ""
        length = min(len(words), int(width))
        while length and stringWidth(words[:length]+suffix, "Helvetica", 10) > width:
            length -= 1
        if " " in words[:length]:
            length = words.rfind(" ", 0, length+1)
        _text(c, x, y+13*line, words[:length]+suffix)
        words = words[length:].lstrip()


def _block(c, x, top, width, height, fill):
    c.setFillColor(HexColor(fill))
    c.rect(x, _PAPER[1]-top-height, width, height, fill=1, stroke=0)


def _layout(c, x, spec):
    """Scale down just the furniture diagram, keeping the map sample full size."""
    binding = spec["reviewed_proposal"]
    colors = spec["style"]["palette"]
    sheet = spec["print"]
    page_width = (sheet["trim_width_in"] + 2*sheet["bleed_in"]) * 72
    page_height = (sheet["trim_height_in"] + 2*sheet["bleed_in"]) * 72
    w, h = binding["frame_pt"]
    scale = 62 / 666
    folio = binding["answers"]["composition"] == "folio"
    top = 56 if folio else 128

    def draw(a, b, dx, dy, role):
        _block(c, x+a*scale, 332+b*scale, dx*scale, dy*scale, colors[role])

    draw(0, 0, page_width, page_height, "paper")
    draw(63, top, w, h, "woodland")
    if folio:
        draw(63, top+h+20, w*.49, 18, "ink")
        for offset in (20, 41, 62):
            draw(63+w*.61, top+h+offset, w*.39, 9, "ink")
    else:
        draw(63, 36, w, 32, "ink")
        draw(63, 105, w, 9, "ink")
    c.setStrokeColor(HexColor(_RULE))
    c.setLineWidth(.6)
    c.rect(x, 280-page_height*scale, page_width*scale, page_height*scale)


def _column(c, x, number, option):
    spec = option["spec"]
    binding = spec["reviewed_proposal"]
    answers = binding["answers"]
    colors = spec["style"]["palette"]
    edition = answers["edition"]
    _text(c, x, 135, f"{number:02}", 10, "Helvetica-Bold", _MUTED)
    _text(c, x+21, 136, edition.title(), option["treatment"]["title_pt"], font_names(edition)["Title"])
    _text(c, x+_WIDTH, 135, answers["composition"].upper(), 9, "Helvetica-Bold", _MUTED, right=True)
    _text(c, x, 272, f"{binding['label_pt']} pt {font_names(edition)['Strong']}   /   {answers['symbols']} stops", 10)
    weights = option["treatment"]
    _text(c, x, 288, f"{weights['trail_pt']:g} pt trail   /   {weights['casing_pt']:g} pt casing   /   "
          f"{weights['stream_pt']:g} pt stream")
    for i, role in enumerate(("ink", "route", "stream", "water", "woodland", "contour", "land", "road", "paper")):
        _block(c, x+i*(_WIDTH+1)/9, 303, (_WIDTH+1)/9-1, 11, colors[role])
    _layout(c, x, spec)
    _text(c, x+74, 347, "Key below" if answers["composition"] == "folio" else "Key above", 11, "Helvetica-Bold")
    _text(c, x+74, 365, f"{answers['inks'].capitalize()} inks", 10)
    texture = "Tree symbols" if edition == "alpine" else "Woodland fill"
    _text(c, x+74, 382, texture + (" with hatching" if binding["hatch"] else ""), 10)
    _block(c, x, 410, _WIDTH, .6, _RULE)
    _copy(c, x, 433, option["reasons"]["emphasis"], _WIDTH, 3)
    _copy(c, x, 481, option["reasons"]["labels"], _WIDTH, 3)
    _text(c, x, 539, f"option-{number}.mapspec.json", 10, "Helvetica-Bold")
    _text(c, x+_WIDTH, 539, option["spec_sha256"][:12], 10, "Courier", _MUTED, right=True)


def _title(c, value):
    title = " ".join(value.split())
    try:
        title.encode("cp1252")
    except UnicodeEncodeError:
        title = "See draft for title"
    face = "Times-Roman"
    size = min(31, 229 / max(1, stringWidth(title, face, 1)))
    if size < 18:
        size = 18
        while stringWidth(title+"...", face, size) > 229:
            title = title[:-1]
        title = title.rstrip()+"..."
    _text(c, 32, 74, title, size, face)


def write(record, path):
    """Write a new, deterministic US Letter proof beside its numbered MapSpecs."""
    options = record["options"]
    if record["version"] != "design-2" or not 1 <= len(options) <= 3:
        raise ValueError("Expected one to three print designs")
    data = BytesIO()
    c = Canvas(data, pagesize=_PAPER, invariant=True)
    c.setTitle("Print design comparison")
    c.setAuthor("ChartChandler")
    spec = options[0]["spec"]
    binding = spec["reviewed_proposal"]
    _text(c, 32, 32, "CHARTCHANDLER     /     PRINT DESIGN", 9, "Helvetica-Bold", _MUTED)
    sheets = binding["page_count"]
    _text(c, 760, 32, f"{sheets} sheet{'s' if sheets != 1 else ''}    /    1:{binding['scale']:,}",
          10, "Helvetica-Bold", _MUTED, right=True)
    _title(c, spec["title"])
    _text(c, 277, 52, "TASK", 9, "Helvetica-Bold", _MUTED)
    _copy(c, 332, 52, record["confirmed_answers"]["purpose"], 428, 2)
    _text(c, 277, 83, "READERS", 9, "Helvetica-Bold", _MUTED)
    _copy(c, 332, 83, record["confirmed_answers"]["audience"], 428, 1)
    _block(c, 32, 101, 728, 1.2, _INK)
    offsets = [32+(3-len(options))*124.5+249*i for i in range(len(options))]
    for n, (x, option) in enumerate(zip(offsets, options, strict=True), 1):
        _column(c, x, n, option)
    _block(c, 32, 557, 728, .6, _RULE)
    _text(c, 32, 572, "Print at 100% for actual type and symbol sizes. "
          "The diagrams are schematic. The lines and sample label are invented.")
    _text(c, 32, 586, "Review the full draft before approval.", 10, "Helvetica-Bold")
    if rejected := record.get("rejections"):
        noun = "design" if len(rejected) == 1 else "designs"
        _text(c, 760, 586, f"Preflight excluded {len(rejected)} {noun}. See designs.json for details.",
              10, "Helvetica", _MUTED, right=True)
    c.save()
    writer = PdfWriter(clone_from=BytesIO(data.getvalue()))
    for x, option in zip(offsets, options, strict=True):
        writer.pages[0].merge_transformed_page(_specimen(option["spec"]), Transformation().translate(x, 355))
    with path.open("xb") as output:
        writer.write(output)
