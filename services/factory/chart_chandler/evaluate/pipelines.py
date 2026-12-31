"""Independent checks on the ink, glyph and symbol evidence in composed PDFs."""
import math
import re

from shapely.geometry import Point

from .atlas import require

CHOICES = dict(pipeline=("reportlab", "press"), inks=("standard", "alternative"),
               symbols=("round", "diamond"))

# Frozen at design handoff. Never source a color or a typeface from a renderer.
_ALTERNATIVE = {
    "atlas-survey-v1": "F7F9FF 182547 80BDDF EBEFF7 94194B FFFDFA 18648C 9F93AB C9DFDB",
    "atlas-heath-v1": "FBF8E8 272418 93CCE2 F8F1D5 8B260E FFFDFA 155B89 B59472 92AF78",
    "atlas-ink-v1": "FAFAFA 101010 9E9E9E F0F0F0 262626 FFFFFF 626262 ABABAB CECECE",
}
_PRESS = {
    "field": ("Helvetica-Bold", "Helvetica", "Helvetica-Bold"),
    "classic": ("Times-Italic", "Times-Roman", "Times-Bold"),
    "transit": ("Courier-Bold", "Helvetica", "Helvetica-Bold"),
    "alpine": ("Helvetica-BoldOblique", "Helvetica", "Helvetica-BoldOblique"),
}


def palette(answers, profile):
    from .registry import _palette
    if CHOICES.keys() & answers.keys():
        require("composition" in answers and all(answers.get(k) in allowed for k, allowed in CHOICES.items()),
                "Incomplete print treatment")
    if answers.get("inks") != "alternative":
        return _palette(profile)
    roles = "paper ink water land route road stream contour woodland".split()
    return {role: "#" + rgb for role, rgb in zip(roles, _ALTERNATIVE[profile].split(), strict=True)}


def check_fonts(page, edition, pipeline):
    resources = [ref.get_object() for ref in page.page["/Resources"]["/Font"].values()]
    if pipeline == "press":
        title, key, stop = _PRESS[edition]
        require({str(f["/BaseFont"])[1:] for f in resources} == {title, key, stop}
                and all(f["/Subtype"] == "/Type1" and f["/Encoding"] == "/WinAnsiEncoding"
                        and "/FontDescriptor" not in f for f in resources), "Incorrect standard PDF fonts")
        return title, stop
    require(resources and all(f["/Subtype"] == "/TrueType" and "/FontFile2" in f["/FontDescriptor"]
                              for f in resources), "Expected embedded TrueType fonts")
    return None


def check_colors(page, palette, frame):
    # The frame ground and page stock are the two large areas outside the
    # thematic layer controls. Require opaque matching fills on their actual paths.
    def painted(mark, key):
        color = mark["fill"]
        expected = [v / 255 for v in bytes.fromhex(palette[key][1:])]
        return mark["fill_opacity"] == 1 and color and math.dist(color, expected) < .001

    marks = page.get_drawings()
    for area, key in ((page.rect, "paper"), (frame, "land")):
        require(any(math.dist(mark["rect"], area) < .05 and painted(mark, key) for mark in marks),
                f"Missing {key} background ink")
    require(not any(re.search(r"\b(press pipeline|reportlab|pypdf|diamond symbols|alternative inks|frieze|folio|"
                              r"poppler|pdfium|pdftoppm|compositor|(?:atlas|survey) preparation|classic lettering)\b",
                              span["text"], re.I) for span in page.marks.spans), "Exposed production cue")


def stop_candidate(mark):
    """Exclude rectangles used as label masks and the unclosed compass arrow."""
    kind = mark["items"][0][0]
    return kind == "c" or (kind == "l" and len(mark["items"]) == 4 and mark["fill_opacity"])


def stop_path(mark, symbols, radius, centre, halo, paper, preceding=None):
    """Check the four vertices, circular control handles and the stop surround."""
    items = mark["items"]
    code = "l" if symbols == "diamond" else "c"
    require(len(items) == 4 and all(segment[0] == code for segment in items), "Wrong stop symbol")
    x, y = centre
    vertices = [(x, y-radius), (x+radius, y), (x, y+radius), (x-radius, y)]
    # Start at any vertex, in either winding direction. A crossing does not qualify.
    sequence = []
    for segment in items:
        start, end = segment[1], segment[-1]
        index = min(range(4), key=lambda i: math.dist(start, vertices[i]))
        require(math.dist(start, vertices[index]) < .01, "Wrong stop vertex")
        sequence.append(index)
        if code == "c":
            k = 4 * (math.sqrt(2)-1) / 3
            for a, b, handle in [(start, end, segment[2]), (end, start, segment[3])]:
                expected = (a[0] + k*(b[0]-x), a[1] + k*(b[1]-y))
                require(math.dist(handle, expected) < .01, "Distorted round stop")
    require(len(set(sequence)) == 4 and all((sequence[i]-sequence[i-1]) % 2 == 1
            and math.dist(items[i-1][-1], items[i][1]) < .01 for i in range(4)), "Disconnected stop")
    if halo and symbols == "diamond":
        require(not mark["stroke_opacity"] and preceding and preceding["items"] == items
                and not preceding["fill_opacity"], "Missing separate diamond surround")
        mark = preceding
    if halo:
        require(mark["stroke_opacity"] == 1 and mark["color"] and math.dist(mark["color"], paper) < .001
                and abs(mark["width"]-1.4) < .01 and not (mark["dash"] or ([], 0))[0], "Wrong stop surround")
    else:
        require(not mark["stroke_opacity"], "Unexpected stroke on stop sample or centre")


def contour(mark, symbols, key=False):
    pattern, phase = mark["dash"] or ([], 0)
    expected = [3, 1.5] if symbols == "diamond" else []
    require(list(pattern) == expected and mark["stroke_opacity"] == 1 and (not key or phase == 0),
            "Wrong contour symbol or key")
    return phase


def registration(sheet, control):
    for xy, phase in sheet["contours"]:
        anchor = Point(xy)
        original = min(control["contours"], key=lambda line: line.distance(anchor))
        require(original.distance(anchor) < .01
                and abs(math.remainder(original.project(anchor)-phase, 4.5)) < .01,
                "Contour dash phase differs from projected chainage")
