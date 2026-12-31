"""Standalone, script-free review of a planning result."""
from html import escape
import re

from ..data.catalog import SCALES, SOURCES


def _footprint(pages, target):
    """Preserve the actual projected aspect and positions, inverting only SVG's y axis."""
    boxes = [p["extent"] for p in pages]
    west, south = min(b[0] for b in boxes), min(b[1] for b in boxes)
    east, north = max(b[2] for b in boxes), max(b[3] for b in boxes)
    width, height = east - west, north - south
    unit = max(width / 440, height / 204)
    marks = []
    for n, (x0, y0, x1, y1) in enumerate(boxes, 1):
        x = (x0 - west - width / 2) / unit
        y = (north - y1 - height / 2) / unit
        w, h = (x1 - x0) / unit, (y1 - y0) / unit
        marks.append(f'<rect x="{x:.4f}" y="{y:.4f}" width="{w:.4f}" height="{h:.4f}" '
                     'fill="#55877c" fill-opacity=".23" stroke="#173d36" stroke-width="1.5"/>'
                     f'<text x="{x+w/2:.4f}" y="{y-6:.4f}">{n:02}</text>')
    path = " ".join(f"{(x-west-width/2)/unit:.4f},{(north-y-height/2)/unit:.4f}" for x,y in target)
    return f"""<svg role="img" viewBox="-260 -130 520 260" aria-labelledby="frames">
<title id="frames">North-up sheet footprints, numbered from west to east</title>
<defs><pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
<path d="M20 0H0V20" fill="none" stroke="#c6d2c8"/></pattern></defs>
<rect x="-260" y="-130" width="520" height="260" fill="url(#grid)"/>
<g text-anchor="middle" fill="#173d36" font-family="Georgia,serif" font-size="19">
{''.join(marks)}</g>
<polyline points="{path}" fill="none" stroke="#993715" stroke-width="2.8" stroke-linejoin="round"/></svg>"""


def _text(value):
    return escape(str(value))


def _list(lines):
    return "<ul>" + "".join(f"<li>{_text(line)}</li>" for line in lines) + "</ul>"


def _palette(colors):
    swatches = []
    for name, color in sorted(colors.items()):
        if not re.fullmatch(r"#[A-Fa-f0-9]{6}", color):
            raise ValueError("Invalid swatch")
        swatches.append(f'<li><span style="background:{color}"></span>'
                        f'{_text(name).capitalize()}<code>{color}</code></li>')
    return '<ul class="palette">' + "".join(swatches) + "</ul>"


def _facts(rows):
    return "<dl>" + "".join(f"<div><dt>{label}</dt><dd>{_text(value)}</dd></div>"
                            for label, value in rows) + "</dl>"


def _scale(layout):
    return f'1:{layout["scale"]:,}'


def _frame(layout):
    w, h = layout["frame_pt"]
    return f"{w / 72:g} × {h / 72:g} in"


def _options(layouts):
    if not layouts:
        return "<p>No other layout fits these constraints.</p>"
    rows = "".join(f'<tr><th scope="row">{_text(layout["family"]).capitalize()}</th>'
                   f'<td>{_scale(layout)}</td><td>{_text(layout["page_count"])}</td>'
                   f'<td>{_frame(layout)}</td></tr>' for layout in layouts)
    return f"""<table aria-label="Other layouts"><thead><tr><th>Layout</th><th>Scale</th>
<th>Sheets</th><th>Frame</th></tr></thead><tbody>{rows}</tbody></table>"""


def _design(result):
    design, answers = result["design"], result["answers"]
    source = answers["geography"].get("source")
    title = SOURCES[source]["title"] if source else "Custom extent"
    needs = ", ".join(need.replace("_", " ") for need in answers["needs"])
    medium = {"print": "Print", "web": "Web", "both": "Print + web"}[design["medium"]]
    constraints = [
        ("Page budget", f'Up to {answers["page_budget"]}'),
        ("Priority", answers.get("priority", "detail").replace("_", " ").capitalize()),
        ("Layout request", answers.get("layout", "auto").capitalize()),
        ("Media request", answers.get("medium", "auto").capitalize()),
        ("Scale limit", f'1:{answers.get("max_denominator", SCALES[-1]):,}'),
        ("Min. ground width", f'{answers.get("min_width_m", 0):,} m'),
    ]
    chosen = [
        ("Delivery", medium), ("Layout", design["family"].capitalize()),
        ("Sheets", design["page_count"]), ("Reference scale", _scale(design)),
        ("Map frame", _frame(design)), ("Labels", f'{design["label_pt"]} pt'),
    ]
    west, south, east, north = map(_text, design["extent"])
    bounds = "Source bounds" if source else "Requested bounds"
    target = "synthetic trail" if source else "requested boundary"
    overlap = " Darker bands mark shared coverage." if len(design["pages"]) > 1 else ""
    return f"""<section class="pair lead">
<div><small>Reader task</small><h1>{_text(title)}</h1>
<p class="task">{_text(answers["purpose"])}</p>
<p><strong>Audience</strong> · {_text(answers["audience"])}</p>
<p><strong>Needs</strong> · {_text(needs)}</p>{_facts(constraints)}</div>
<div><small>Proposed layout</small><figure>{_footprint(design["pages"], design["target_path"])}
<figcaption>Sheet footprints · {_text(design["crs"])} · North up. The line shows the {target}.{overlap}</figcaption></figure>
{_facts(chosen)}</div></section>
<p class="extent">{bounds} (WGS84) · West {west}° · South {south}° · East {east}° · North {north}°</p>
<section class="pair"><div><h2>Why this design</h2>{_list(design["reasons"])}</div>
<div><h2>Visual hierarchy</h2>{_list(design["hierarchy"])}
<small>{_text(design["profile_id"])}</small>{_palette(design["palette"])}</div></section>
<section class="pair"><div><h2>Other layouts</h2>{_options(result["alternatives"])}</div>
<div><h2>Next steps</h2>{_list(result["next_steps"])}</div></section>"""


def html(result: dict) -> str:
    """Format a validated planning result without granting any execution authority."""
    status = result["status"]
    heading = {"needs_input": "More information needed", "blocked": "Planning blocked",
               "proposed": "Design proposal"}[status]
    if status == "proposed":
        content = _design(result)
    else:
        answers = result["answers"]
        task = ""
        if isinstance(answers, dict) and isinstance(answers.get("purpose"), str):
            task = f'<p class="task">{_text(answers["purpose"])}</p>'
        content = f"""<section class="questions"><h1>{heading}</h1>{task}
{_list(result["questions"])}<h2>Next steps</h2>{_list(result["next_steps"])}</section>"""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{heading} · Chart Chandler</title><style>{_STYLE}</style></head>
<body><header><b>Chart Chandler</b><small>{heading} · For review only</small></header>
<main>{content}</main>
<footer>Local planning only · This review grants no approval to render or publish.</footer>
</body></html>"""


_STYLE = """
*{box-sizing:border-box}
body{max-width:1180px;margin:auto;padding:0 clamp(18px,5vw,70px);background:#faf9f3;color:#173d36;
 font:16px/1.5 "Avenir Next",system-ui,sans-serif;overflow-wrap:anywhere}
header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;
 padding:24px 0 16px;border-bottom:2px solid}
b{font:bold 24px Georgia,serif;letter-spacing:-.045em}
small,dt{font:bold 11px/1.4 "Avenir Next",system-ui,sans-serif;letter-spacing:.1em;text-transform:uppercase}
small{display:block;color:#924728}
h1,h2,.task{font:normal 28px/1.16 Georgia,serif;letter-spacing:-.025em;margin:0 0 16px}
h1{font-size:clamp(38px,4.6vw,60px);letter-spacing:-.045em;margin-top:12px}
.task{font-size:clamp(22px,2.2vw,30px);line-height:1.28}
p{margin:8px 0}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(24px,5vw,72px);
 border-top:1px solid #b2c1b6;padding:32px 0}
.lead{border:0;padding-bottom:0}
.lead>div{display:flex;flex-direction:column}
figure{margin:16px 0}
svg{display:block;background:#ecf0e8;width:100%}
dl{margin:auto 0 0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
dl:before{content:"";grid-column:1/-1;border-top:1px solid #b2c1b6;margin-top:10px}
dt,figcaption,.extent,footer,code{color:#50665e}
dd{margin:4px 0 0;font-weight:600;font-variant-numeric:tabular-nums}
figcaption,.extent,footer{font-size:14px;margin:8px 0 0}
.extent{margin:24px 0 16px}
ul{padding-left:18px;margin:0}
li{margin-bottom:10px;break-inside:avoid}
li::marker{color:#924728}
ul+small,h2:not(:first-child){margin-top:24px}
.palette{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));list-style:none;
 gap:14px;padding:0;margin-top:12px}
.palette li{margin:0;font-size:14px;font-weight:600}
span{display:block;height:24px;border:1px solid #173d3640;margin-bottom:4px;print-color-adjust:exact}
code{display:block;font-size:12px;font-weight:400}
table{width:100%;text-align:left;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
td,th{border-bottom:1px solid #ccd3c8;padding:8px 6px 8px 0}
footer{border-top:2px solid #173d36;padding:16px 0 30px}
.questions{max-width:680px;margin:42px 0}
@media screen and (max-width:825px){.pair{grid-template-columns:1fr}dl{column-gap:10px}}
@media screen and (max-width:470px){dl{grid-template-columns:1fr 1fr}table{font-size:13px}}
@media print{
 body{padding:0;background:white;font-size:10pt}
 header,.pair,footer{padding:12pt 0}
 .pair{gap:20pt}
 h1{font-size:28pt}
 h2,.task{font-size:16pt}
 h2,small{break-after:avoid}
 dl{grid-template-columns:1fr 1fr;gap:6pt}
 figure,dl,.palette,tr{break-inside:avoid}
 table,.palette li,figcaption,.extent,footer{font-size:9pt}
}
"""
