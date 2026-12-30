"""Page geometry in points from top left, and bounded CPU rasterization."""
import math
from threading import RLock
from typing import NamedTuple

from PIL import Image
import pypdfium2 as pdfium
import pypdfium2.raw as raw_pdf


class Point(NamedTuple):
    x: float
    y: float


class Rect(tuple):
    __slots__ = ()

    def __new__(cls, *args):
        if len(args) == 1:
            args = tuple(args[0])
        if not args:
            args = (0, 0, 0, 0)
        if len(args) != 4:
            raise ValueError("Expected four page coordinates")
        return super().__new__(cls, map(float, args))

    x0 = property(lambda self: self[0])
    y0 = property(lambda self: self[1])
    x1 = property(lambda self: self[2])
    y1 = property(lambda self: self[3])
    width = property(lambda self: self.x1 - self.x0)
    height = property(lambda self: self.y1 - self.y0)
    is_empty = property(lambda self: self.width <= 0 or self.height <= 0)
    is_valid = property(lambda self: all(map(math.isfinite, self)) and self.width >= 0 and self.height >= 0)

    def __contains__(self, other):
        x, y, right, bottom = other
        return self.x0 <= x <= right <= self.x1 and self.y0 <= y <= bottom <= self.y1

    def intersects(self, other):
        return not (self & other).is_empty

    def __and__(self, other):
        return Rect(max(self.x0, other[0]), max(self.y0, other[1]),
                    min(self.x1, other[2]), min(self.y1, other[3]))

    def __or__(self, other):
        if self.is_empty:
            return Rect(other)
        if other.is_empty:
            return self
        return Rect(min(self.x0, other[0]), min(self.y0, other[1]),
                    max(self.x1, other[2]), max(self.y1, other[3]))

    def __add__(self, offsets):
        return Rect(a + b for a, b in zip(self, offsets, strict=True))

    def __mul__(self, scale):
        return Rect(x * scale for x in self)


# PDFium cannot be called concurrently, even with separate documents.
PDFIUM_LOCK = RLock()


def raster(raw: bytes, index: int, dpi: int, clip=None) -> Image.Image:
    """Render at explicit integer dimensions. Never scale a crop to fill the page."""
    with PDFIUM_LOCK, pdfium.PdfDocument(raw) as doc:
        page = doc[index]
        # Multiply before dividing. ceil(450 * (300 / 72)) would add a column.
        w, h = (math.ceil(points * dpi / 72) for points in page.get_size())
        if min(w, h) < 1 or w * h > 40_000_000:
            raise ValueError("Invalid or oversized PDF raster")
        x, y, right, bottom = 0, 0, w, h
        if clip is not None:
            x, y, right, bottom = (round(v * dpi / 72) for v in clip)
            x, y, right, bottom = max(0, x), max(0, y), min(w, right), min(h, bottom)
            if x >= right or y >= bottom:
                raise ValueError("Empty PDF crop")
        # Cropping an already painted sheet preserves antialiasing at subpixel edges.
        bitmap = pdfium.PdfBitmap.new_native(w, h, raw_pdf.FPDFBitmap_BGR)
        try:
            bitmap.fill_rect((255, 255, 255, 255), 0, 0, w, h)
            raw_pdf.FPDF_RenderPageBitmap(bitmap, page, 0, 0, w, h, 0, 0)
            image = bitmap.to_pil().convert("RGB")
            return image.crop((x, y, right, bottom)) if clip is not None else image
        finally:
            bitmap.close()
