"""Vector sheets in top-left typographic points, drawn with native ReportLab marks."""
from importlib.metadata import version
from pathlib import Path

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from ...pdf_support import raster


def pdf_versions():
    return {name: version(name) for name in ("reportlab", "pypdfium2", "pypdf", "pillow")}


class Font:
    """Measure with the same TrueType face used for PDF subsetting."""
    def __init__(self, fontfile):
        self.name = "ChartChandler-" + Path(fontfile).stem.replace(" ", "-")
        if self.name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(self.name, fontfile))

    def text_length(self, text, fontsize):
        return pdfmetrics.stringWidth(text, self.name, fontsize)


class Sheets:
    """Fixed trim and bleed for a book of equally sized synthetic sheets."""

    def __init__(self, path, title, initial_font, size=(450, 666), *, neutral=False):
        self.path = path
        width, self.height = size
        self.rect = (0, 0, width, self.height)
        self.canvas = Canvas(str(path), pagesize=size, invariant=True, pageCompression=1,
                             initialFontName=initial_font.name, bleedBox=self.rect,
                             trimBox=(9, 9, width-9, self.height-9))
        self.canvas.setTitle(title)
        self.neutral = neutral
        self.canvas.setAuthor("" if neutral else "Chart Chandler")
        self.canvas.setCreator("" if neutral else "Chart Chandler")
        if neutral:
            self.canvas.setProducer("")
        self.count = 0

    def start(self, heading=None):
        if self.count:
            self.canvas.showPage()
        self.count += 1
        if heading:
            key = f"sheet-{self.count}"
            self.canvas.bookmarkPage(key)
            self.canvas.addOutlineEntry(heading, key)
        return self.count

    def save(self, *, rasterize=None):
        self.canvas.save()
        if self.neutral:
            # Serialize a clean document to omit library comments outside the PDF objects.
            # Preserve the original page objects, embedded type, boxes and non-identifying title.
            from pypdf import PdfWriter
            from io import BytesIO
            writer = PdfWriter(clone_from=BytesIO(self.path.read_bytes()))
            writer.write(self.path)
        raw = self.path.read_bytes()
        for index in range(self.count):
            image = (rasterize or raster)(raw, index, 300)
            image.save(self.path.with_name(f"page-{index+1:02}.png"), dpi=(300, 300))

    def text(self, x, y, label, font, size, color):
        self.canvas.setFont(font.name, size)
        self.canvas.setFillColorRGB(*color)
        self.canvas.drawString(x, self.height-y, label)

    def image(self, path, x, y, width, height):
        # ImageReader keys the PDF resource by content, independent of staging path.
        self.canvas.drawImage(ImageReader(str(path)), x, self.height-y-height, width, height)

    def _paint(self, color, fill, width):
        if color is not None:
            self.canvas.setStrokeColorRGB(*color)
            self.canvas.setLineWidth(width)
        if fill is not None:
            self.canvas.setFillColorRGB(*fill)
        return dict(stroke=int(color is not None), fill=int(fill is not None))

    def draw_rect(self, bounds, *, color, fill=None, width=1, fill_opacity=1):
        x, y, right, bottom = bounds
        style = self._paint(color, fill, width)
        if fill_opacity != 1:
            self.canvas.saveState()
            self.canvas.setFillAlpha(fill_opacity)
        self.canvas.rect(x, self.height-bottom, right-x, bottom-y, **style)
        if fill_opacity != 1:
            self.canvas.restoreState()

    def draw_circle(self, center, radius, *, color, fill, width=1):
        x, y = center
        self.canvas.circle(x, self.height-y, radius, **self._paint(color, fill, width))

    def draw_oval(self, bounds, *, color, fill):
        x, y, right, bottom = bounds
        self.canvas.ellipse(x, self.height-bottom, right, self.height-y, **self._paint(color, fill, 1))

    def draw_line(self, a, b, *, color, width, dashes=()):
        self._paint(color, None, width)
        if dashes:
            self.canvas.setDash(dashes)
        self.canvas.line(a[0], self.height-a[1], b[0], self.height-b[1])
        if dashes:
            self.canvas.setDash()

    def draw_polyline(self, coords, *, color, fill=None, width=1, line_join=0, close_path=False):
        path = self.canvas.beginPath()
        x, y = coords[0]
        path.moveTo(x, self.height-y)
        for x, y in coords[1:]:
            path.lineTo(x, self.height-y)
        if close_path:
            path.close()
        self.canvas.setLineJoin(line_join)
        self.canvas.drawPath(path, **self._paint(color, fill, width))
