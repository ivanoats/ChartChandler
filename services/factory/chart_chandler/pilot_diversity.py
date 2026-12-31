"""Supplement to the sealed S13 operator report. Never used to build a reader deck."""
from html import escape
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from urllib.parse import quote

from .contracts import save
from .evaluate.diversity import summarize
from .evaluate.diversity_marks import measure


def analyze(factory, pin, protocol, specs, records):
    """Consume only final renders in the disposable, replayed registry."""
    candidates = []
    editions = {}
    scales = {}
    for brief, record in zip(protocol["briefs"], records, strict=True):
        if brief["practice"]:
            continue
        key = brief["id"]
        binding = record["binding"]
        outputs = factory.jobs.status(binding["job_id"])["outputs"]
        render = outputs["render"]
        source, = brief["sources"]
        group = brief["task"], source["sha256"]
        if scales.setdefault(group, brief["scale"]) != brief["scale"]:
            raise ValueError(f"Mixed scales for task {brief['task']} at brief {key}")
        marks = measure(specs[key], factory.jobs.runs / render, factory.jobs.runs / outputs["source"])
        sheets = record["sheets"]
        hashes = [binding["artifacts"][name] for name in sheets]
        candidates.append(dict(id=key, task=brief["task"], geography=source["sha256"], hashes=hashes, **marks))
        editions[key] = dict(edition=brief["edition"], composition=brief.get("composition"),
                             landscape=Path(source["uri"]).stem.replace("-", " ").title(),
                             scale=brief["scale"], render=render, sheets=sheets, hashes=hashes,
                             candidate_sha256=binding["candidate_sha256"])
    return dict(version="s13-operator-2", manifest_sha256=pin, plan_version=protocol["version"],
                accepted=False, outcome="inspection-only", editions=editions, **summarize(candidates))


def write(root, report):
    """Place only derived operator files beside the study. Never append to an existing report."""
    target = Path(mkdtemp(prefix="s13-diversity-", dir=root.parent))
    try:
        save(target / "diversity.json", report)
        (target / "index.html").write_text(html(report, root.name), encoding="utf-8")
    except Exception:
        rmtree(target)
        raise
    return dict(version=report["version"], manifest_sha256=report["manifest_sha256"], accepted=False,
                report=str(target / "index.html"), measurements=str(target / "diversity.json"),
                briefs=len(report["groups"]), candidates=len(report["editions"]),
                pairs=sum(len(group["pairs"]) for group in report["groups"]))


def _pair(row, names):
    reason = "Exact sheets" if row["exact"] else "Close" if row["close"] else "Distinct"
    detail = "Incomplete" if row["missing"] else "Shape changed" if row["shape_changed"] else "Same shape"
    role = max(sorted(row["roles"]), key=row["roles"].get, default="")
    return f"""<tr class="{'close' if row['close'] else ''}">
<th scope="row">{names[row['left']]} / {names[row['right']]}</th>
<td>{row['palette']:.2f} <small>{escape(role) if row['palette'] else ''}</small></td>
<td>{row['labels']:.2%}</td><td>{row['symbols']:.2%}</td><td>{row['frame']:.2%}</td>
<td>{detail}</td><td>{reason}</td></tr>"""


def _brief(group, editions, prefix, number):
    keys = group["candidates"]
    first = editions[keys[0]]
    title = escape(first["landscape"])
    names = {key: escape(editions[key]["edition"].title()) for key in keys}
    cards = []
    for key in keys:
        item = editions[key]
        base = prefix + quote(item["render"]) + "/"
        image = base + quote(item["sheets"][0])
        caption = escape((item["composition"] or "default").title())
        cards.append(f"""<a href="{base}atlas.pdf"><img src="{image}" alt="{title}, sheet 1" loading="lazy">
<b>{names[key]}</b> · {caption}<br><small>1:{item['scale']:,} · PDF ↗</small></a>""")
    rows = "".join(_pair(row, names) for row in group["pairs"])

    def sets(field):
        return " · ".join(" + ".join(names[k] for k in cluster) for cluster in group[field])

    count = group["effective_designs"]
    noun = "design" if count == 1 else "designs"
    return f"""<section id="brief-{number}">
<h2>{title} <small> / {escape(group['task'])}</small></h2>
<p><b>{count} effective {noun}</b> from {len(keys)} candidates.
{group['close_neighbors']} with a close neighbor. {len(group['exact_groups'])} distinct sheet sets.</p>
<div class="sheets">{''.join(cards)}</div>
<div class="scroll" tabindex="0" role="region" aria-label="{title} distances">
<table><thead><tr><th scope="col">Pair</th><th scope="col">ΔE00 · role</th>
<th scope="col">Labels</th><th scope="col">Stops</th><th scope="col">Frame</th>
<th scope="col">Shape</th><th scope="col">Comparison</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>By appearance · {sets('clusters')}<br>By sheet hashes · {sets('exact_groups')}</p>
<a href="#top">Back to briefs ↑</a></section>"""


def html(report, folder):
    prefix = "../" + quote(folder, safe="") + "/operator/registry/"
    groups = report["groups"]
    editions = report["editions"]
    navigation = "".join(f'<a href="#brief-{i}">{escape(editions[g["candidates"][0]]["landscape"])} · {escape(g["task"])}</a>'
                         for i, g in enumerate(groups, 1))
    sections = "".join(_brief(g, editions, prefix, i) for i, g in enumerate(groups, 1))
    thresholds = report["method"]["thresholds"]
    pairs = [pair for g in groups for pair in g["pairs"]]
    count = len(pairs)
    close = sum(g["close_neighbors"] for g in groups)
    context = ""
    if pairs and all(pair["shape_changed"] or pair["palette"] > thresholds["palette"] * (1 + 1e-12)
                     or pair["frame"] > thresholds["frame"] * (1 + 1e-12) for pair in pairs):
        context = ("<p>Every pair already differs in palette, frame or stop shape beyond these limits. "
                   "The design count alone tells us nothing about variety in label placement.</p>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src 'self' file:;style-src 'unsafe-inline';base-uri 'none'">
<title>Design diversity · S13 operator report</title>
<style>
*{{box-sizing:border-box}}body{{max-width:1120px;margin:auto;padding:clamp(14px,3vw,40px);
font:16px/1.5 system-ui,sans-serif;color:#183c35;background:#faf9f3}}
header,nav,.sheets{{display:flex;flex-wrap:wrap;gap:10px}}header{{justify-content:space-between;
letter-spacing:.1em;text-transform:uppercase;font-size:.8rem;font-weight:700;border-bottom:2px solid;padding-bottom:10px}}
h1,h2{{font:normal clamp(2rem,5vw,3.6rem)/1.1 Georgia,serif;margin:.6em 0 .4em}}h2{{font-size:2rem}}
small{{font:normal .85rem system-ui;color:#495f56}}a{{color:#185545;text-underline-offset:4px}}
nav a{{border:1px solid #91a69a;padding:5px 10px}}a:hover,a:focus-visible{{background:#e1eddf}}
section{{border-top:2px solid #993a1c;margin-top:28px;padding-top:6px}}
.sheets{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:20px 0}}
.sheets a{{text-decoration:none}}img{{display:block;width:100%;border:1px solid #adbeb2;margin-bottom:6px}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
th,td{{text-align:right;border-bottom:1px solid #c8d5ca;padding:8px;white-space:nowrap;font-size:.93rem}}
th:first-child{{text-align:left}}thead{{background:#e1eddf}}.close{{background:#fbe9ce;color:#6d2b0d}}
p{{max-width:78ch}}summary{{cursor:pointer;font-weight:600}}details{{margin:18px 0}}
@media(max-width:700px){{.sheets{{grid-template-columns:repeat(2,1fr);gap:10px}}}}
</style><header id="top">ChartChandler · S13<span>Private operator report · v2</span></header>
<main><h1>Design diversity</h1>
<p>{len(groups)} briefs · {len(editions)} maps · {count} comparisons · {close} maps with a close neighbor</p>
<p>Compare editions made for the same task and landscape. Open a first sheet to inspect the full PDF.
A close pair warrants inspection only. These measurements cannot approve or reject a map.</p>{context}
<nav aria-label="Briefs">{navigation}</nav>
<details><summary>How to read the distances</summary>
<p>Each distance is the maximum across all sheets. The table rounds values for display.
The comparison uses the full values in the JSON file. A close pair requires matching stops and shapes,
a palette difference at most {thresholds['palette']:g} ΔE00 per role, label movement up to {thresholds['labels']:.1%}
and stop movement up to {thresholds['symbols']:.1%} in frame coordinates, and frame movement up to
{thresholds['frame']:.1%} in page coordinates. Each axis runs from zero to one. Moving only the frame counts once.</p>
<p>Every pair in a design group must be close. A plus sign joins editions in one group. Missing marks, roles or sheets prevent a close match.
Sheet sets match only if the ordered PNG hashes match. Typefaces and linework can differ even in a close pair.
Practice maps are excluded.</p></details>
<a href="diversity.json">All distances and source hashes (JSON)</a>{sections}</main></html>"""
