"""Read the marks actually painted in synthetic PDFs, independently of producer plans.

pdfminer supplies decoded drawing operators, CTMs and glyph metrics. Keep the
graphics state alpha and text object boundaries that flat extraction loses.
Measurements use page points from the top left, before raster rounding.
"""
from copy import copy
from functools import cached_property
from io import BytesIO
from math import isfinite
from pathlib import Path
from struct import unpack_from

from pdfminer.converter import PDFPageAggregator
from pdfminer.layout import LTCurve, LTRect
from pdfminer.pdffont import TrueTypeFont
from pdfminer.pdfinterp import PDFGraphicState, PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.pdftypes import dict_value, resolve1, stream_value
from pdfminer.psparser import literal_name
from pdfplumber.utils import extract_words
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from ..pdf_support import Point, Rect, raster

TEXT_PRESERVE_SPANS = 1
csRGB = "RGB"


class _State(PDFGraphicState):
    fill_alpha = stroke_alpha = 1.0

    def copy(self):
        return copy(self)


class _Interpreter(PDFPageInterpreter):
    """Track /ca and /CA through save/restore and nested forms."""

    inherited = None

    def init_state(self, ctm):
        super().init_state(ctm)
        self.graphicstate = self.inherited or _State()

    def subinterp(self):
        child = super().subinterp()
        child.inherited = self.graphicstate.copy()
        return child

    def do_Do(self, name):
        try:
            super().do_Do(name)
        finally:
            self.device.set_ctm(self.ctm)

    def do_gs(self, name):
        states = dict_value(self.resources["ExtGState"])
        values = dict_value(states[literal_name(name)])
        for key, attr in (("ca", "fill_alpha"), ("CA", "stroke_alpha")):
            if key in values:
                alpha = float(resolve1(values[key]))
                if not 0 <= alpha <= 1:
                    raise ValueError("Invalid PDF opacity")
                setattr(self.graphicstate, attr, alpha)

    def do_BT(self):
        super().do_BT()
        self.device.text_object += 1


def _rgb(color):
    if isinstance(color, (float, int)):
        color = (color,) * 3
    if len(color) != 3 or not all(0 <= c <= 1 for c in color):
        raise ValueError("Expected RGB or gray ink")
    return tuple(color)


def _bounds(chars):
    return Rect(min(c["x0"] for c in chars), min(c["top"] for c in chars),
                max(c["x1"] for c in chars), max(c["bottom"] for c in chars))


def _vertical_metrics(font):
    # The PDF descriptor can use shorter typographic metrics than the
    # embedded TrueType horizontal header. Keep the more conservative
    # bounds so a font subset cannot make a collision disappear.
    ascent, descent = font.get_ascent(), font.get_descent()
    if "FontFile2" in font.descriptor:
        data = stream_value(font.descriptor["FontFile2"]).get_data()
        tables = TrueTypeFont(font.fontname, BytesIO(data)).tables
        units, = unpack_from(">H", data, tables[b"head"][0] + 18)
        above, below = unpack_from(">hh", data, tables[b"hhea"][0] + 4)
        if not units:
            raise ValueError("Invalid embedded font metrics")
        ascent, descent = max(ascent, above / units), min(descent, below / units)
    return ascent, descent


class _Measurements(PDFPageAggregator):
    def __init__(self, manager, height):
        super().__init__(manager)
        self.height = height
        self.drawings, self.images, self.groups = [], [], []
        self.text_object = 0
        self.group_key = None
        self.show_index = -1
        self.metrics = {}

    def bounds(self, item):
        return Rect(item.x0, self.height - item.y1, item.x1, self.height - item.y0)

    def render_image(self, name, stream):
        self.images.append(dict(bbox=self.bounds(self.cur_item), width=stream["Width"], height=stream["Height"]))

    def paint_path(self, state, stroke, fill, evenodd, path):
        # PDFPageAggregator recursively splits multi-subpath operators.
        # A rectangle operator already closes the path. Some PDFs close
        # it again explicitly before painting it.
        while len(path) > 1 and path[-1][0] == path[-2][0] == "h":
            path = path[:-1]
        count = len(self.cur_item)
        start_index = len(self.drawings)
        super().paint_path(state, stroke, fill, evenodd, path)
        if sum(op[0] == "m" for op in path) > 1:
            # pdfminer already emitted the subpaths individually. Retain
            # their shared origin so inspectors can reject compound fills
            # where treating each ring as solid could erase a hole.
            if fill:
                for part in self.drawings[start_index:]:
                    part["compound_fill"] = True
            return
        if len(self.cur_item) == count:
            return
        mark = self.cur_item._objs[-1]
        if not isinstance(mark, LTCurve):
            raise ValueError("Unsupported PDF mark")
        rect = self.bounds(mark)
        items = []
        if isinstance(mark, LTRect):
            items.append(("re", rect))
        else:
            start = None
            for command, *coords in mark.original_path:
                points = [Point(x, self.height-y) for x, y in coords]
                if command == "h":
                    continue
                if command == "l":
                    items.append(("l", start, points[0]))
                elif command in ("c", "v", "y"):
                    items.append(("c", start, *points))
                start = points[-1]
        if items:
            self.drawings.append(dict(rect=rect, items=items, width=mark.linewidth, dash=state.dash,
                                      color=_rgb(state.scolor) if stroke else None,
                                      fill=_rgb(state.ncolor) if fill else None,
                                      stroke_opacity=state.stroke_alpha if stroke else 0,
                                      fill_opacity=state.fill_alpha if fill else 0))
            if fill and any(op[0] == "h" for op in path[:-1]):
                # A segment after closepath restarts at the subpath origin.
                self.drawings[-1]["compound_fill"] = True

    def render_string(self, textstate, seq, ncs, graphicstate):
        self.show_index += 1
        self.mode = textstate.render % 4
        super().render_string(textstate, seq, ncs, graphicstate)

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate):
        advance = super().render_char(matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate)
        char = self.cur_item._objs[-1]
        stroke = graphicstate.stroke_alpha if self.mode in (1, 2) else 0
        fill = graphicstate.fill_alpha if self.mode in (0, 2) else 0
        if not (stroke or fill):
            return advance
        rgb = _rgb(graphicstate.ncolor if fill else graphicstate.scolor)
        color = int.from_bytes(bytes(round(c * 255) for c in rgb), "big")
        x, y = matrix[4], self.height - matrix[5]
        size = char.size
        # LTChar allocates exactly one em vertically. Include the actual
        # font ascender and descender where they extend past that box.
        box = self.bounds(char)
        if font not in self.metrics:
            self.metrics[font] = _vertical_metrics(font)
        ascent, descent = self.metrics[font]
        top = min(box.y0, y - ascent * size)
        bottom = max(box.y1, y - descent * size)
        key = self.text_object, color, size, y, font.fontname
        if key != self.group_key:
            self.groups.append(dict(origin=(x, y), size=size, color=color, chars=[], show=self.show_index,
                                    font=font.fontname.split("+")[-1]))
            self.group_key = key
        self.groups[-1]["chars"].append(dict(text=char.get_text().replace("\t", " ").replace("\xa0", " "),
                                           x0=box.x0, x1=box.x1, top=top, bottom=bottom,
                                           doctop=top, upright=char.upright))
        return advance

    @cached_property
    def spans(self):
        return [dict(group, bbox=_bounds(group["chars"]), text="".join(c["text"] for c in group["chars"]))
                for group in self.groups]


class _Pixels:
    def __init__(self, image, dpi):
        self.image, self.dpi = image, dpi
        self.width, self.height = image.size

    @property
    def samples(self):
        return self.image.tobytes()

    def pixel(self, x, y):
        return self.image.getpixel((x, y))

    def save(self, path):
        self.image.save(path, dpi=(self.dpi, self.dpi))


class Page:
    def __init__(self, raw, number, page, content, manager):
        self.raw, self.number, self.page = raw, number, page
        self.content, self.manager = content, manager
        self.rotation = page.rotation
        if page.user_unit != 1 or self.rotation:
            raise ValueError("Unsupported PDF page transform")
        for attr in ("mediabox", "cropbox", "trimbox", "bleedbox"):
            box = Rect(*map(float, getattr(page, attr)))
            if not all(map(isfinite, box)) or box.is_empty:
                raise ValueError("Invalid PDF page box")
            setattr(self, attr, box)
        self.rect = self.cropbox

    @cached_property
    def marks(self):
        data = _Measurements(self.manager, self.mediabox.height)
        _Interpreter(self.manager, data).process_page(self.content)
        return data

    def get_text(self, kind="text", *, flags=0):
        spans = self.marks.spans
        if kind == "text":
            return "\n".join(span["text"] for span in spans)
        if kind == "dict":
            return {"blocks": [{"lines": [{"spans": spans}]}]}
        if kind == "blocks":
            return [(*span["bbox"], span["text"]) for span in spans]
        if kind == "words":
            return [(w["x0"], w["top"], w["x1"], w["bottom"], w["text"])
                    for span in spans for w in extract_words(span["chars"], use_text_flow=True)]
        raise ValueError("Unknown PDF extraction format")

    def search_for(self, text):
        return [span["bbox"] for span in self.marks.spans if span["text"].strip() == text]

    def get_drawings(self):
        return self.marks.drawings

    def get_image_info(self):
        return self.marks.images

    def get_pixmap(self, *, dpi, clip=None, alpha=False, colorspace=csRGB):
        if alpha or colorspace != csRGB:
            raise ValueError("Expected RGB raster")
        return _Pixels(raster(self.raw, self.number, dpi, clip=clip), dpi)

    def get_fonts(self):
        return [(ref.idnum,) for ref in self.page["/Resources"]["/Font"].values()]


class Document(list):
    def __init__(self, raw):
        self.reader = PdfReader(BytesIO(raw))
        manager = PDFResourceManager()
        sources = zip(self.reader.pages, PDFPage.get_pages(BytesIO(raw)), strict=True)
        super().__init__(Page(raw, i, page, content, manager) for i, (page, content) in enumerate(sources))

    def extract_font(self, key):
        font = self.reader.get_object(key)
        if "/DescendantFonts" in font:
            font = font["/DescendantFonts"][0].get_object()
        descriptor = font["/FontDescriptor"]
        data, = [descriptor[k].get_data() for k in ("/FontFile", "/FontFile2", "/FontFile3") if k in descriptor]
        return (font["/BaseFont"], None, None, data)

    def close(self):
        self.clear()
        self.reader.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def open(path=None, *, stream=None, filetype="pdf"):
    if filetype != "pdf":
        raise ValueError("Expected PDF")
    try:
        return Document(Path(path).read_bytes() if stream is None else stream)
    except PdfReadError as error:
        raise ValueError("Unreadable PDF") from error
