"""Render a common island plan to a vector sheet or a self-contained SVG viewer."""
from base64 import b64encode
from html import escape
from PIL.ImageColor import getrgb

from ..contracts import ROOT
from ..data.salish import CREDIT, TRADEMARK, WARNING
from .print.vector import Sheets
from .typefaces import FOLDER, font_bytes, typeface


def draw(spec, plan, output):
    if spec["medium"] == "print":
        _sheet(spec["title"], plan, output)
    else:
        _viewer(plan, output)


def _sheet(title, plan, output):
    c = {k: tuple(channel / 255 for channel in getrgb(v)) for k, v in plan["palette"].items()}
    ink, accent, white = c["ink"], c["crossing"], c["paper"]
    sans, bold, serif = map(typeface, ("Sans", "Strong", "Title"))
    sheet = Sheets(output / "atlas.pdf", title, sans, size=(810, 630))
    sheet.start()
    sheet.text(45, 46, "WASHINGTON     /     INTERISLAND FERRY CROSSINGS", bold, 9, accent)
    sheet.text(44, 77, title, serif, 32, ink)
    sheet.text(706, 46, "2025", bold, 10, ink)
    sheet.text(706, 74, "1:75,000", bold, 11, ink)
    sheet.draw_line((686, 37), (686, 76), color=c["shore"], width=.7)
    sheet.draw_rect((45, 90, 765, 522), color=None, fill=c["water"])

    def line(points, **kw):
        sheet.draw_polyline([(45+x, 90+y) for x, y in points], line_join=1, **kw)

    for polygon in plan["land"]:
        line(polygon, color=c["shore"], fill=c["land"], width=.65, close_path=True)
    for x, y, name in plan["island_names"]:
        sheet.text(45+x, 90+y, name, sans, 9, c["secondary"])
    sheet.canvas.setLineCap(1)
    for color, width in ((white, 5), (accent, 2.5)):
        for path in plan["paths"]:
            line(path, color=color, width=width)
    cue = plan["departure"]
    line(cue["path"], color=white, width=5)
    line(cue["path"], color=c["departure"], width=3)
    line(cue["head"], color=None, fill=c["departure"], close_path=True)
    for stop in plan["stops"]:
        sheet.draw_circle((45+stop["x"], 90+stop["y"]), 5, color=white, fill=ink, width=1.8)
        x, y = 45+stop["left"], 90+stop["baseline"]
        sheet.text(x, y, stop["name"], bold, 14, ink)
    sheet.canvas.setLineCap(0)
    sheet.draw_rect((45, 90, 765, 522), color=c["shore"], width=.7)
    sheet.draw_line((45, 544), (73, 544), color=accent, width=2.5)
    sheet.text(82, 548, "Ferry crossing", bold, 11, ink)
    sheet.draw_circle((190, 544), 5, color=None, fill=ink)
    sheet.text(202, 548, "Terminal", bold, 11, ink)
    sheet.draw_polyline([(270, 544), (281, 539), (281, 542.5), (299, 542.5),
                         (299, 545.5), (281, 545.5), (281, 549)], color=None, fill=c["departure"], close_path=True)
    sheet.text(306, 548, cue["legend"], bold, 9, c["departure"])
    sheet.draw_line((574, 546), (574+plan["bar"], 546), color=ink, width=2)
    for x in (574, 574+plan["bar"]/2, 574+plan["bar"]):
        sheet.draw_line((x, 541), (x, 547), color=ink, width=1)
    sheet.text(658, 548, "2 km", bold, 10, ink)
    sheet.text(735, 548, "N", bold, 10, ink)
    sheet.draw_polyline([(750, 551), (756, 534), (762, 551), (756, 547)],
                        fill=ink, color=None, close_path=True)
    sheet.draw_line((45, 562), (765, 562), color=c["shore"], width=.6)
    sheet.text(45, 578, CREDIT, sans, 9, ink)
    sheet.text(45, 591, TRADEMARK, sans, 9, ink)
    sheet.text(495, 578, WARNING, bold, 10, accent)
    sheet.text(495, 591, "Local review proof   /   NAD83 · UTM zone 10N", sans, 9, ink)
    sheet.save()


def _points(path):
    return " ".join(f"{x:.4f},{y:.4f}" for x, y in path)


def _viewer(plan, output):
    c = plan["palette"]
    ink = c["ink"]
    marks = [f'<rect width="720" height="432" fill="{c["water"]}"/>']
    for polygon in plan["land"]:
        marks.append(f'<path class="land" fill="{c["land"]}" stroke="{c["shore"]}" stroke-width=".65" '
                     f'stroke-linejoin="round" d="M{_points(polygon)}Z"/>')
    for x, y, name in plan["island_names"]:
        marks.append(f'<text class="island-name" xml:space="preserve" x="{x}" y="{y}" font-family="Sans" font-size="9" fill="{c["secondary"]}">{name}</text>')
    for role, color, width in (("casing", "white", 5), ("crossing", c["crossing"], 2.5)):
        for path in plan["paths"]:
            marks.append(f'<polyline class="{role}" points="{_points(path)}" fill="none" stroke="{color}" '
                         f'stroke-linecap="round" stroke-linejoin="round" stroke-width="{width}"/>')
    cue = plan["departure"]
    marks.append(f'<polyline stroke="white" stroke-width="5" fill="none" points="{_points(cue["path"])}"/>'
                 f'<polyline class="departure" stroke="{c["departure"]}" stroke-width="3" fill="none" '
                 f'stroke-linejoin="round" points="{_points(cue["path"])}"/>'
                 f'<polygon class="departure-tip" fill="{c["departure"]}" points="{_points(cue["head"])}"/>')
    buttons = []
    for stop in plan["stops"]:
        x, y, key, name = stop["x"], stop["y"], stop["id"], escape(stop["name"])
        marks.append(f'<circle id="dot-{key}" class="terminal" cx="{x}" cy="{y}" r="5" fill="{ink}" '
                     'stroke="white" stroke-width="1.8"/>')
        marks.append(f'<text id="name-{key}" class="terminal-label" x="{stop["left"]}" y="{stop["baseline"]}" '
                     f'font-size="14" font-family="Strong" fill="{ink}" stroke="white" stroke-width="2" '
                     f'paint-order="stroke">{name}</text>')
        buttons.append(f'<button type="button" data-stop="{key}" data-x="{x}" data-y="{y}" '
                       f'data-island="{escape(stop["island"])}">{name}</button>')
    marks.append(f'<g id="map-key" transform="translate(565 411)" fill="{ink}">'
                 '<rect x="-9" y="-16" width="153" height="26" rx="3" fill="white" fill-opacity=".92"/>'
                 f'<line class="scale-bar" x2="{plan["bar"]}" stroke="{ink}" stroke-width="2"/>'
                 f'<path d="M0,0v-5 M{plan["bar"]/2},0v-5 M{plan["bar"]},0v-5" stroke="{ink}"/>'
                 '<text x="83" y="1" font-family="Strong" font-size="11">2 km</text>'
                 '<text x="118" y="1" font-family="Strong" font-size="10">N</text>'
                 '<path d="M129,4l5,-16 5,16 -5,-4Z"/></g>')
    fonts = "".join(f"@font-face{{font-family:{role};src:url(data:font/ttf;base64,"
                    f"{b64encode(font_bytes(role)).decode()}) format('truetype')}}" for role in ("Sans", "Strong", "Title"))
    html = (ROOT / "apps/map-export/islands.html").read_text()
    for key, value in dict(MAP="".join(marks), BUTTONS="".join(buttons), FONTS=fonts,
                           CREDIT=CREDIT, TRADEMARK=TRADEMARK, WARNING=WARNING, DEPARTURE=cue["legend"]).items():
        html = html.replace(f"@@{key}@@", value)
    for license_file in (FOLDER / "LICENSE", ROOT / "LICENSE"):
        html += "<!--\n" + license_file.read_text().replace("-->", "-- >") + "\n-->\n"
    (output / "index.html").write_text(html)
