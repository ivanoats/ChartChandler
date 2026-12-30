"""Independent synthetic PDF marks for fault tests. No renderer imports."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from .pdf_support import Rect


class Sheet:
    def __init__(self, width, height):
        self.size = width, height
        self.boxes = {}
        self.marks = []

    def set_trimbox(self, rect):
        self.boxes["trimBox"] = tuple(rect)

    def set_bleedbox(self, rect):
        self.boxes["bleedBox"] = tuple(rect)

    def point(self, xy):
        return xy[0], self.size[1] - xy[1]

    def insert_text(self, xy, text, fontsize=11, color=(0, 0, 0)):
        def draw(page):
            page.setFont("Helvetica", fontsize)
            page.setFillColorRGB(*color)
            page.drawString(*self.point(xy), text)
        self.marks.append(draw)

    def draw_line(self, start, end, color=(0, 0, 0), width=1):
        self.draw_polyline([start, end], color=color, width=width, closePath=False)

    def draw_polyline(self, points, color=(0, 0, 0), width=1, closePath=True):
        def draw(page):
            page.setLineWidth(width)
            page.setStrokeColorRGB(*color)
            path = page.beginPath()
            path.moveTo(*self.point(points[0]))
            for point in points[1:]:
                path.lineTo(*self.point(point))
            if closePath:
                path.close()
            page.drawPath(path)
        self.marks.append(draw)

    def draw_circle(self, xy, radius):
        self.marks.append(lambda page: page.circle(*self.point(xy), radius))

    def draw_rect(self, box, color=(0, 0, 0), fill=None, fill_opacity=1):
        rect = Rect(box)

        def draw(page):
            if color:
                page.setStrokeColorRGB(*color)
            if fill:
                page.setFillColorRGB(*fill)
                page.setFillAlpha(fill_opacity)
            page.rect(rect.x0, self.size[1]-rect.y1, rect.width, rect.height,
                      stroke=int(color is not None), fill=int(fill is not None))
        self.marks.append(draw)


class Fixture:
    def __init__(self):
        self.pages = []

    def new_page(self, width=595, height=842):
        self.pages.append(Sheet(width, height))
        return self.pages[-1]

    def tobytes(self):
        stream = BytesIO()
        canvas = Canvas(stream, invariant=True)
        for page in self.pages:
            canvas.setPageSize(page.size)
            canvas.setTrimBox(page.boxes.get("trimBox"))
            canvas.setBleedBox(page.boxes.get("bleedBox"))
            for mark in page.marks:
                canvas.saveState()
                mark(canvas)
                canvas.restoreState()
            canvas.showPage()
        canvas.save()
        return stream.getvalue()

    def save(self, path):
        Path(path).write_bytes(self.tobytes())


@contextmanager
def open():
    yield Fixture()
