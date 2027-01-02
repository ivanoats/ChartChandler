"""A6. Synthetic maps with planted faults, and the finding each fault should produce."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
from time import sleep
from urllib.parse import urlsplit

from PIL import Image, ImageDraw
from pypdf import PdfWriter
from reportlab.lib.colors import CMYKColor, HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from chart_chandler.contracts import ROOT

# Fault name to the (check, severity) that must appear. Written before the reviewer ran.
PRINT_FAULTS = {
    "page-size": ("page-size", "serious"), "text-size": ("text-size", "serious"),
    "text-contrast": ("text-contrast", "serious"), "image-resolution": ("image-resolution", "serious"),
    "fonts": ("fonts", "serious"), "line-width": ("line-width", "moderate"),
    "color-vision": ("color-vision", "moderate"),
}
WEB_FAULTS = {
    "text-size": ("text-size", "serious"), "text-contrast": ("text-contrast", "serious"),
    "page-contrast": ("text-contrast", "serious"), "attribution": ("attribution", "serious"),
    "keyboard": ("keyboard", "serious"), "errors": ("errors", "serious"), "color-vision": ("color-vision", "moderate"),
    "svg": ("text-contrast", "serious"), "scaled": ("text-size", "serious"), "names": ("names", "moderate"),
    "district": ("text-contrast", "serious"), "phone-credit": ("attribution", "serious"),
}
SIZE = "8x10in"


def printed(fault=None, *, rotate=0, cmyk=False, scale=1):
    """An 8 by 10 inch harbor map. `scale` draws through a transform, as many exporters do."""
    font = "OutsideSans"
    if font not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font, str(ROOT / "assets/fonts/liberation/LiberationSans-Regular.ttf")))
    out = BytesIO()
    width, height = (612, 792) if fault == "page-size" else (576, 720)
    c = Canvas(out, pagesize=(width, height), trimBox=(0, 0, width, height))
    c.saveState()
    c.scale(1/scale, 1/scale)

    def size(v):
        return v * scale

    c.setFillColor(HexColor("#eef1ea"))
    c.rect(0, 0, size(width), size(height), stroke=0, fill=1)
    pixels = 150 if fault == "image-resolution" else 900
    relief = Image.linear_gradient("L").resize((pixels, pixels)).point(lambda v: 205 + v // 8).convert("RGB")
    c.drawImage(ImageReader(relief), size(72), size(300), size(216), size(216))
    # Artwork cropped away but still in the file
    c.drawImage(ImageReader(relief.resize((40, 40))), size(-400), size(300), size(216), size(216))
    c.setLineWidth(size(.05))
    c.line(size(700), size(100), size(900), size(100))
    c.setFont("Courier", size(3))
    c.drawString(size(700), size(300), "Beyond the edge")
    for color, points in (("#c8553d" if fault == "color-vision" else "#0b5cad", (60, 120, 500, 520)),
                          ("#7f8a1f" if fault == "color-vision" else "#e07b00", (60, 520, 500, 140))):
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(size(.1 if fault == "line-width" else 2))
        c.line(*map(size, points))
    c.setLineWidth(size(8))  # a heavy bar is not its own background
    c.setStrokeColor(HexColor("#16222c"))
    c.line(*map(size, (60, 60, 300, 60)))
    c.setFillColor(HexColor("#16222c"))
    c.setFont(font, size(4))
    c.drawString(size(330), size(100), "Covered note")  # the box drawn next hides it
    c.setFillColor(HexColor("#eef1ea"))
    c.rect(size(320), size(90), size(60), size(20), stroke=0, fill=1)
    c.setFillColor(CMYKColor(.6, .5, .4, .8) if cmyk else HexColor("#16222c"))
    c.setFont(font, size(20))
    c.drawString(size(60), size(670), "Larch Harbor walks")
    c.setFont("Helvetica" if fault == "fonts" else font, size(3.8 if fault == "text-size" else 9))
    c.drawString(size(330), size(560), "Gull Point")
    if fault == "text-contrast":
        c.setFillColor(HexColor("#b8bdb2"))
    c.drawString(size(330), size(600), "Mill Cove")
    c.restoreState()
    c.save()
    if rotate:  # reportlab would also swap the page edges, and cut off the map
        writer = PdfWriter(clone_from=out)
        writer.pages[0].rotate(rotate)
        out = BytesIO()
        writer.write(out)
    return out.getvalue()


def picture(pixels=(2400, 3000), ink="#16222c"):
    image = Image.new("RGB", pixels, "#eef1ea")
    draw = ImageDraw.Draw(image)
    draw.line((100, 100, pixels[0]-100, pixels[1]-100), fill=ink, width=max(4, pixels[0] // 60))
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


@contextmanager
def website():
    """Serve the synthetic web map. Yields its address and the requests received."""
    library = ROOT / "apps/map-export/node_modules/maplibre-gl/dist"
    page, seen = Path(__file__).with_name("map.html"), []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            seen.append(("GET", path))
            if path == "/tile.svg":
                sleep(3)
            target = {"/": page, "/wide": page, "/plain": page.with_name("plain.html"),
                      "/openlayers": page.with_name("openlayers.html"), "/google": page.with_name("google.html"),
                      "/scroll": page.with_name("scroll.html"), "/tile.svg": page.with_name("tile.svg")}.get(path)
            if path.startswith("/ol/"):
                target = ROOT / "node_modules/ol" / {"ol.js": "dist/ol.js"}.get(Path(path).name, "ol.css")
            if path.startswith("/lib/"):
                target = library / Path(path).name
            if not target or not target.is_file():
                return self.send_error(404)
            kind = {".html": "text/html", ".css": "text/css", ".mjs": "text/javascript", ".js": "text/javascript",
                    ".svg": "image/svg+xml"}.get(target.suffix, "text/plain")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.end_headers()
            body = target.read_bytes()
            if path == "/wide":  # without this line a phone shrinks the whole page to fit
                body = body.replace(b'<meta name="viewport" content="width=device-width,initial-scale=1">', b"")
            self.wfile.write(body)

        def do_POST(self):
            seen.append(("POST", self.path))
            self.send_error(500)

        def log_message(self, *args):
            """Keep requests out of the test output."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/", seen
        finally:
            server.shutdown()
