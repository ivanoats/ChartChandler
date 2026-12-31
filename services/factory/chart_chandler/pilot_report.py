"""Private operator summary. Public task pages never link back here."""
from html import escape


def _print_choices(brief):
    engine = "Press" if brief["pipeline"] == "press" else "ReportLab"
    text = f'{engine} · {brief["inks"]} palette · {brief["symbols"]} stops'
    if "preparation" in brief:
        text += f' · {brief["preparation"]} preparation · {brief["lettering"]} labels · {brief["rasterizer"]}'
    return text


def html(protocol, records, controls):
    sets = {}
    trials = []
    staged = protocol["version"] == "s13-plan-6"
    crossed = staged or protocol["version"] == "s13-plan-5"
    composed = crossed or protocol["version"] == "s13-plan-4"
    guided = composed or protocol["version"] == "s13-plan-3"
    for brief, record in zip(protocol["briefs"], records, strict=True):
        hashes = tuple(record["binding"]["artifacts"][name] for name in record["sheets"])
        group = brief["edition"].title() if guided else sets.setdefault(hashes, chr(65 + len(sets)))
        if "composition" in brief:
            group += " · " + brief["composition"].title()
        if crossed:
            group += "<br>" + escape(_print_choices(brief))
        source = brief["sources"][0]["uri"].split("/")[-1].split(".")[0].replace("-", " ").title()
        href = "registry/{job_id}/attempts/{attempt_id}/artifacts/atlas.pdf".format(**record["binding"])
        trials.append(f"""<tr><td>{escape(brief['id'])}</td><td>{escape(brief['family'].title())}</td>
<td><a href="{escape(href)}">{escape(source)} ↗</a></td><td>1:{brief['scale']:,}</td>
<td>{len(hashes)}</td><td>{group}</td><td>{len(record['attempts'])}</td>
<td>{record['elapsed_seconds']:.1f} s</td></tr>""")
    navigation = "".join(f'<a href="../decks/{i:02}/index.html">Order {i:02} ↗</a>' for i in range(1, 5))
    if guided:
        navigation += '<a href="styles.html">Compare styles ↗</a>'
    analysis = controls["analysis"]["conditions"]["deterministic"]
    metrics = []
    for key, title in (("accuracy", "Answer accuracy"), ("seconds", "Time in seconds"),
                       ("confidence", "Confidence / 5")):
        row = analysis[key]
        interval = row["interval_95"]
        bounds = "Unavailable" if not interval else f"{interval[0]:.3f} – {interval[1]:.3f}"
        metrics.append(f'<tr><td>{title}</td><td>{row["mean"]:.3f}</td>'
                       f'<td>{row["brief_variance"]:.3f}</td><td>{bounds}</td></tr>')
    dimensions = []
    for key, stats in analysis["dimensions"].items():
        kappa = stats["fleiss_kappa"]
        coefficient = "Undefined" if kappa is None else f"{kappa:.3f}"
        dimensions.append(f'<tr><td>{escape(key.replace("_", " ").capitalize())}</td>'
                          f'<td>{stats["exact_agreement"]["mean"]:.1%}</td>'
                          f'<td>{stats["mean_absolute_gap"]["mean"]:.2f}</td><td>{coefficient}</td></tr>')
    description = ("Each task uses a different landscape. Every task occurs twice in each half across the four orders. "
                   "The sheets and previews omit publisher marks. Open a place name for its PDF. "
                   "Use one order only to avoid seeing these tasks again."
                   if protocol["version"] == "s13-plan-2" else
                   "Repeated maps share a letter. Open a place name for its PDF. Reader familiarity could affect repeat tasks.")
    total = sum(len(r["attempts"]) for r in records)
    sheets = sum(len(r["sheets"]) for r in records)
    intro = "Inspect four randomized orders of the same twelve print tasks. Each deck hides the answer key and production records."
    figures = f"{total} attempts produced {sheets} final sheet presentations across {len(sets)} distinct map sets."
    if guided:
        intro = ("Each order starts with four optional practice maps with worked answers. "
                 "The twelve main tasks use separate landscapes and hide all solutions.")
        figures = f"{total} attempts produced {len(records)} maps and {sheets} sheets."
        description = ("Each main task appears in a different style in each order. Each style occurs three times per order. "
                       "The four practice maps appear last in this table and never enter the calculations. "
                       "Choose a place name to open its PDF.")
    if crossed:
        description += (" Each order uses six main maps per renderer. Across orders every combination of "
                        "layout, renderer, palette and stop shape appears three times. The shared reader "
                        "shows PNGs only. All maps belong to one deterministic production condition.")
    elif composed:
        description += (" Two independent designs place the key above or below the map. "
                        "Each question appears twice in each layout across orders. "
                        "All maps come from the same deterministic pipeline.")
    if staged:
        description += (" All eight combinations of geography, label placement and rasterization occur "
                        "six times in the main assignments. Each order uses both options six times per stage.")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
<title>Atlas pilot · Operator report</title>
<style>
*{{box-sizing:border-box}}body{{background:#faf9f3;color:#143b36;font:16px/1.55 "Avenir Next",system-ui,sans-serif;
max-width:1020px;padding:24px;margin:auto}}header,nav,footer{{display:flex;flex-wrap:wrap;gap:16px}}
header{{justify-content:space-between;font-size:13px;font-weight:700;letter-spacing:.11em;text-transform:uppercase;
border-bottom:2px solid;padding-bottom:12px}}strong,header span{{color:#963e21}}h1,h2{{font:normal 32px/1.2 Georgia,serif;
letter-spacing:-.03em;margin:30px 0 10px}}h1{{font-size:clamp(34px,5vw,56px)}}p{{max-width:78ch;margin:.5rem 0 1rem}}
a{{color:#185545;text-underline-offset:4px;font-weight:600}}nav a{{background:#143b36;color:#fff;
padding:9px 18px;text-decoration:none}}a:hover{{text-decoration:underline}}div{{overflow:auto}}
table{{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}}
th,td{{padding:8px 9px;border-bottom:1px solid #bdccc4;white-space:nowrap}}
th{{background:#e4ebe5;font-size:14px}}th:first-child,td:first-child,.jobs :is(td,th):nth-child(-n+3){{text-align:left}}
section{{border-top:2px solid #963e21;margin-top:32px}}footer{{padding:25px 0}}
</style>
<header>ChartChandler · S13<span>Operator report · Synthetic only</span></header>
<main><h1>Atlas reading rehearsal</h1>
<p>{intro}
No one participated and these previews collect no responses.</p>
<nav>{navigation}</nav>
<h2>Factory run</h2>
<p>{figures}
{description}</p>
<p><strong>Pending human review.</strong> The deterministic baseline passed its measured checks. Model conditions and
professional references were unavailable. No comparison or release was authorized.</p>
<div tabindex="0"><table class="jobs"><thead><tr><th>Brief</th><th>Task</th><th>PDF</th><th>Scale</th>
<th>Sheets</th><th>{'Style' if guided else 'Set'}</th><th>Attempts</th><th>Worker</th></tr></thead><tbody>{''.join(trials)}</tbody></table></div>
<section><h2>Calculation checks</h2>
<p><strong>All values below come from generated test answers.</strong> The software creates four artificial responses
per task. These values exercise the analysis and cannot establish reader performance or map quality.</p>
<div tabindex="0"><table><thead><tr><th>Test measure</th><th>Mean</th><th>Brief variance</th>
<th>95% resampling interval</th></tr></thead><tbody>{''.join(metrics)}</tbody></table></div>
<h2>Simulated agreement</h2>
<div tabindex="0"><table><thead><tr><th>Dimension</th><th>Exact match</th><th>Mean gap</th><th>Fleiss’ κ</th>
</tr></thead><tbody>{''.join(dimensions)}</tbody></table></div>
<p>No paired estimates or sample size recommendation. The study design and margins still need independent review.</p>
</section></main><footer><a href="plan.json">Plan and limits</a><a href="evidence.json">Candidate evidence</a>
<a href="software-controls.json">Generated controls</a><a href="../manifest.json">File inventory</a></footer></html>"""


def styles(protocol, records):
    """Private same-area comparisons. Never include task text or the answer key."""
    import json
    staged = protocol["version"] == "s13-plan-6"
    crossed = staged or protocol["version"] == "s13-plan-5"
    composed = crossed or protocol["version"] == "s13-plan-4"
    groups = {}
    for brief, record in zip(protocol["briefs"], records, strict=True):
        if brief["practice"]:
            continue
        source = brief["sources"][0]["uri"].split("/")[-1].split(".")[0].replace("-", " ").title()
        label = f"{source} · 1:{brief['scale']:,}"
        href = "registry/{job_id}/attempts/{attempt_id}/artifacts/".format(**record["binding"])
        entry = [href, record["sheets"]]
        if composed:
            entry.append(brief["composition"].title())
        if crossed:
            entry.append(_print_choices(brief))
        groups.setdefault(label, {})[brief["edition"]] = entry
    options = "".join(f'<option>{escape(name)}</option>' for name in groups)
    examples = json.dumps(groups, sort_keys=True).replace("<", r"\u003c")
    title = "One landscape, four print styles"
    lead = ("Compare the same trail at the same scale. The palette follows the brief, including monochrome requirements.\n"
            "Open a PDF to inspect type, stops and the legend at print size.")
    suffix = ""
    caption = "caption"
    if composed:
        title = "Two layouts, four print styles"
        lead = ("Folio puts the title and key below the map and outlines the banks. Frieze moves the key above "
                "the map, adds a graduated border and gives streams a light casing. Compare the same trail "
                "at the same scale. Both layout and print style vary between examples.")
        suffix = ".sort(([a],[b])=>views[a][2].localeCompare(views[b][2]))"
        caption = "views[key][2]+' · '+caption"
    if crossed:
        title = "Two layouts, two rendering pipelines"
        lead = ("Each landscape appears once per order. Press writes PDF drawing commands directly. "
                "ReportLab embeds the selected fonts. Both renderers use both palettes and symbol sets. "
                "The four examples for a landscape vary along several dimensions.")
        caption = "views[key][2]+' · '+views[key][3]"
    if staged:
        lead = ("Each sheet records how its geography was prepared, labels placed and page rasterized. "
                "The source, scale and task stay fixed. Several production choices vary across these four views.")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src 'self' file:;style-src 'unsafe-inline';script-src 'unsafe-inline';base-uri 'none'">
<title>Four print styles · Operator comparison</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1680px;padding:24px 3vw;background:#f4f3ed;color:#213835;
font:16px/1.5 system-ui}a{color:#145647;text-underline-offset:4px}header,div{display:flex;flex-wrap:wrap;
align-items:center;justify-content:space-between;gap:8px}h1{font:normal clamp(32px,4vw,56px)/1.1 Georgia;
margin:12px 0;letter-spacing:-.03em}p{max-width:84ch;margin:0 0 20px}select{max-width:100%;
font:inherit;color:inherit;padding:10px;border:1px solid;background:#fff}main{display:grid;gap:24px 30px;
grid-template-columns:repeat(auto-fit,minmax(min(510px,100%),1fr))}article{border-top:1px solid #79938b}
h2{font-size:19px;margin:10px 0 2px}small{display:block;margin-bottom:10px}figure{display:flex;gap:5px;margin:0}
img{display:block;min-width:0;flex:1;box-shadow:0 1px 4px #1d393a30}a:focus,select:focus{outline:3px solid #be7222}
</style>
<header><a href="index.html">← Operator report</a><span>Fictional geography · No reader data</span></header>
<header><h1>""" + title + """</h1>
<select aria-label="Landscape">""" + options + """</select></header>
<p>""" + lead + """</p>
<main aria-live="polite"></main>
<script>
const maps = """ + examples + """;
const menu = document.querySelector('select');
const main = document.querySelector('main');
function draw(){
  const views = maps[menu.value];
  main.replaceChildren();
  for(const [key,caption] of Object.entries({
    field:'Solid stops and open lettering',classic:'Serif labels and a stitched trail',
    transit:'Boxed labels and ring stops',alpine:'Condensed type and textured woodland'})""" + suffix + """){
    const [folder,pages] = views[key];
    const item = document.createElement('article');
    const name = key[0].toUpperCase()+key.slice(1);
    item.innerHTML = '<div><h2>'+name+'</h2><a>Open PDF ↗</a></div><small>'+""" + caption + """+'</small><figure></figure>';
    const pdf = item.querySelector('a');
    pdf.href = folder+'atlas.pdf';
    pdf.setAttribute('aria-label',name+' PDF');
    for(const [index,file] of pages.entries()){
      const image = new Image();
      image.alt = menu.value+' · '+name+' · Sheet '+(index+1);
      image.src = folder+file;
      item.querySelector('figure').append(image);
    }
    main.append(item);
  }
}
menu.addEventListener('change',draw);
draw();
</script></html>"""
