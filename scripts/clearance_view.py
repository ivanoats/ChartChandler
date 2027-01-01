"""Matched print details for a reader to trace a name to its stop in both editions."""
from html import escape


def detail(sheet, control, readings):
    """Pair measured text geometry with the independently projected point for each name."""
    labels = {label["name"]: label for label in sheet["labels"]}
    locations = {name: dict(point=control["stops"][row["stop_id"]][1], box=labels[name]["box"],
                            steps=labels[name].get("steps"))
                 for name, row in readings.items()}
    return dict(origin=sheet["origin"], media=sheet["media"], frame=control["frame"], stops=locations,
                readings=readings)


def water_area(area):
    if 0 < area < .1:
        return "<0.1 pt²"
    return f"{area:.1f} pt²" if area else "0 pt²"


def focus(i, location, reading):
    x, y = location["point"]
    l, t, r, b = location["box"]
    outline = f'<rect x="{l-1.5}" y="{t-1.5}" width="{r-l+3}" height="{b-t+3}" rx="1.5"/>'
    if location.get("steps"):
        (a, top, c, seam), (e, _, g, bottom) = location["steps"]
        outline = (f'<path stroke-linejoin="round" d="M{a} {top} H{c} V{seam} H{g} V{bottom} '
                   f'H{e} V{seam} H{a} Z"/>')
    contacts = []
    for contact in reading.get("contacts", []):
        cx, cy = contact["point"]
        contacts.append(f'<circle class="contact" cx="{cx}" cy="{cy}" r="3.5"/>')
    line = reading["leader_pt"]
    link = f"{line:.1f} pt leader" if line else "Direct label"
    roads, streams = reading["road_outside_dot"], reading["stream_outside_dot"]
    note = f"{link} · Crossings beyond dots · {roads} road · {streams} stream"
    margin = reading["center_margin_pt"]
    if margin is not None:
        rival = reading["center_nearest_other"]
        nearer = "own stop" if margin > 0 else rival
        note += f" · Center {abs(margin):.1f} pt closer to {nearer}" if margin else " · Center equidistant"
    edge = reading.get("text_margin_pt")
    if edge is not None and edge < 1:
        note += f" · Check text edge ({edge:+.2f} pt margin)"
    if reading["stacked_with"]:
        note += " · Close to " + ", ".join(reading["stacked_with"])
    note += f" · Background over water {water_area(reading['water_backing_pt2'])}"
    return f"""<g data-stop="{i}" data-note="{escape(note)}">
{outline}
<circle cx="{x}" cy="{y}" r="7"/>{"".join(contacts)}</g>"""


def panel(title, name, record, row, view, names, bounds):
    path = escape(record["render"])
    src = f'{path}/page-{row["page"]:02}.png'
    left, top = view["origin"]
    w, h = view["media"]
    x, y, width, height = bounds
    water = sum(item["water_backing_pt2"] for item in view["readings"].values())
    marks = "".join(focus(i, view["stops"][key], view["readings"][key]) for i, key in enumerate(names))
    return f"""<figure><h4>{escape(name)}</h4>
<a href="{src}"><svg role="img" aria-label="{escape(title)} · {escape(name)} · sheet {row['page']}"
viewBox="{left+x} {top+y} {width} {height}"><image href="{src}" width="{w}" height="{h}"/>
<g transform="translate({left} {top})" fill="none" stroke="#a61e69" stroke-width="1.25">{marks}</g></svg></a>
<figcaption>
<div aria-live="polite" class="note"></div>
Leaders {row['leaders']} · {row['leader_total_pt']:.1f} pt total · {row['leader_max_pt']:.1f} pt longest<br>
Crossings beyond dots · {row['road_outside_dot']} road · {row['stream_outside_dot']} stream<br>
Name overlaps · {row['road_hits']} road · {row['stream_hits']} stream<br>
Label backgrounds over water · {escape(water_area(water))}<br>
<a href="{path}/atlas.pdf">Print PDF</a> · <a href="{escape(record['evidence'])}/qa-report.json">Checks</a>
</figcaption></figure>"""


def comparison(title, pair):
    parts = [f"<article><h2>{escape(title)}</h2>"]
    for page, rows in enumerate(zip(*(item["sheets"] for item in pair.values()), strict=True)):
        views = [record["details"][page] for record in pair.values()]
        first, second = views
        names = list(first["stops"])
        if (any(row["page"] != page+1 for row in rows) or first["frame"] != second["frame"]
                or first["stops"].keys() != second["stops"].keys()
                or any(first["stops"][n]["point"] != second["stops"][n]["point"] for n in names)):
            raise ValueError("Unmatched sheets or stops")
        x, y, w, h = first["frame"]
        ys = [v for view in views for d in view["stops"].values() for v in (d["box"][1], d["box"][3], d["point"][1])]
        height = min(h, max(150, max(ys)-min(ys)+36))
        top = max(y, min(h-height, (max(ys)+min(ys)-height)/2))
        parts.append(f'<section><h3>Sheet {page+1}</h3><div class="buttons">')
        for i, key in enumerate(names):
            counts = [len(view["readings"][key].get("contacts", [])) for view in views]
            badge = ""
            if any(counts):
                before, after = counts
                badge = f' <span class="counts">{before} → {after}</span>'
            parts.append(f'<button type="button" aria-pressed="false" data-id="{i}">{escape(key)}{badge}</button>')
        parts.append('</div><div class="pair">')
        for (name, record), row, view in zip(pair.items(), rows, views, strict=True):
            parts.append(panel(title, name, record, row, view, names, (x, top, w, height)))
        parts.append("</div></section>")
    return "".join(parts) + "</article>"


def document(sections):
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Names and stops · ChartChandler</title>
<style>
*{box-sizing:border-box}body{max-width:1260px;margin:auto;padding:clamp(1rem,3vw,3rem);color:#143d37;
background:#f8f7f1;font:16px/1.5 system-ui}
h1,h2{font:normal clamp(2.5rem,5vw,4.7rem)/1.05 Georgia,serif;letter-spacing:-.035em;margin:.4em 0}
h2{font-size:clamp(1.6rem,3vw,2.4rem)}p{max-width:75ch}h3{font-size:1rem;margin-bottom:.5rem}
header,h4{font-size:.8rem;letter-spacing:.09em;text-transform:uppercase;font-weight:650;color:#45635c;margin:0 0 .6rem}
article{border-top:1px solid #92aca1;margin:2rem 0;padding-top:1rem}a{color:#075e67;text-underline-offset:.2em}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:1.25rem}
.buttons{display:flex;flex-wrap:wrap;gap:.5rem;margin-bottom:1rem}
button{font:inherit;padding:.4rem .7rem;color:inherit;border:1px solid #809890;background:transparent;
border-radius:.3rem;cursor:pointer}button:hover{background:#e2ece4}button[aria-pressed=true]{background:#143d37;color:white}
.counts{font-size:.85em;font-weight:650;font-variant-numeric:tabular-nums}
.contact{stroke-width:1;stroke:#a61e69;stroke-dasharray:2 1;filter:drop-shadow(0 0 1px white)}
figure{margin:0;min-width:0}svg{width:100%;display:block}figcaption{margin-top:.6rem;font-size:.93rem}
[data-stop]:not(.visible),.note:empty{display:none}.note{color:#8b1857;font-weight:600;margin:.5rem 0}
section+section{margin-top:2.5rem}@media(max-width:680px){.pair{grid-template-columns:1fr}}
</style><header>ChartChandler · Synthetic print study</header>
<h1>Which stop goes with each name?</h1>
<p>Trace the trail first. Pick a name to highlight its label and dot on both maps. Pick it again to hide the
marks. Numbers beside a name compare leader contacts with roads and streams in the two maps.
Small dashed rings locate those contacts, including ones under a stop dot.
Select a map to open the full sheet. These drafts await human review.</p>
<p>Compare the distance from the label center to its stop and the nearest competing dot.
Name overlaps count text boxes touching road or stream centerlines. Water area counts the union of projected and
printed water under each background. Check a text edge when its advantage over the nearest competing
dot is under 1 pt. A negative margin means the other dot is nearer. Leader length includes the part beneath the stop.
A close pair of names shares at least half the narrower line’s width with a vertical gap under 0.75 em.
<a href="measurements.json">Measurements and file hashes</a></p>""" + "".join(sections) + """
<script>
for(const section of document.querySelectorAll("section")){
  for(const button of section.querySelectorAll("button")){
    button.addEventListener("click",()=>{
      const id=button.getAttribute("aria-pressed")==="true"?null:button.dataset.id;
      for(const item of section.querySelectorAll("button"))item.setAttribute("aria-pressed",String(item.dataset.id===id));
      for(const figure of section.querySelectorAll("figure")){
        let note="";
        for(const mark of figure.querySelectorAll("[data-stop]")){
          const selected=mark.dataset.stop===id;
          mark.classList.toggle("visible",selected);
          if(selected)note=mark.dataset.note;
        }
        figure.querySelector(".note").textContent=note;
      }
    });
  }
}
</script></html>"""
