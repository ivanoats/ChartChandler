"""Operator-only crossed print proofs on Copper Vale. No private rosters or reader tasks."""
from html import escape
from itertools import product
from pathlib import Path
from tempfile import mkdtemp

from chart_chandler.contracts import WORKSPACE, digest, save
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.pilot import _baseline
from chart_chandler.pilot_schedule import COMPOSITIONS, EDITIONS
from chart_chandler.workflow import Factory


def plans():
    for family, edition, composition in product(("overview", "series"), EDITIONS, COMPOSITIONS):
        request = dict(audience="Day walkers", purpose="Follow the route between stops",
                       geography=dict(source="copper-vale"), page_budget=3, medium="print",
                       needs=["water", "paper"], imprint="neutral", layout=family,
                       composition=composition, edition=edition)
        proposal = propose(request)
        spec, = drafts(proposal)
        design = proposal["design"]
        if (design["family"] != family or spec["limits"]["max_cost_usd"] != 0
                or design["page_count"] != (1 if family == "overview" else 2)):
            raise ValueError("Unexpected calibration scope")
        yield dict(id=f"{family}-{edition}-{composition}", request=request,
                   spec_sha256=digest(spec), limits=spec["limits"], scale=design["scale"],
                   pages=design["page_count"]), spec


def gallery(briefs, records):
    """Pair sheets in reading order. Full resolution and vector artwork stay accessible."""
    sections = []
    options = []
    notes = {"folio": "Outlined banks, heavier road edges and a two-column key below the map.",
             "frieze": "Light stream casings, a graduated frame and a key above the map."}
    for family, edition in product(("overview", "series"), EDITIONS):
        pair = [(b, r) for b, r in zip(briefs, records, strict=True)
                if b["request"]["layout"] == family and b["request"]["edition"] == edition]
        if ([b["request"]["composition"] for b, _ in pair] != list(COMPOSITIONS)
                or len({(b["scale"], b["pages"]) for b, _ in pair}) != 1):
            raise ValueError("Unmatched layouts")
        first = pair[0][0]
        for i in range(first["pages"]):
            name = f'{edition.title()} · {family.title()} · 1:{first["scale"]:,}'
            if family == "series":
                name += f' · Sheet {i+1}'
            options.append(f'<option>{name}</option>')
            cards = []
            for brief, row in pair:
                layout = brief["request"]["composition"]
                path = "registry/{job_id}/attempts/{attempt_id}/artifacts/".format(**row["binding"])
                src = escape(path + row["sheets"][i])
                cards.append(f'''<article><header><h2>{layout.title()}</h2>
<a href="{escape(path)}atlas.pdf" aria-label="Open {layout.title()} PDF">PDF ↗</a></header>
<p>{notes[layout]}</p><a href="{src}"><img src="{src}" alt="{layout.title()} · {name}"></a></article>''')
            sections.append(f'<section>{"".join(cards)}</section>')
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src 'self' file:;style-src 'unsafe-inline';script-src 'unsafe-inline';base-uri 'none'">
<title>Copper Vale · Paired layout proofs</title>
<style>
*{box-sizing:border-box}body{max-width:1800px;margin:auto;background:#f3f1e9;color:#143734;
font:16px/1.5 system-ui;padding:2vw 3vw}h1,h2{font:normal clamp(34px,4vw,56px)/1.15 Georgia;margin:10px 0}
h2{font-size:30px}header,footer{display:flex;align-items:center;flex-wrap:wrap;justify-content:space-between;gap:10px}
section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2vw;margin:24px 0}section[hidden]{display:none}
article{border-top:1px solid #587866}p{margin:0 0 12px}article p{font-size:14px;min-height:3em}
img{display:block;width:100%;box-shadow:0 2px 5px #15353028}select{max-width:100%;background:white;
padding:12px;font:inherit;color:inherit}a{color:#145647;text-underline-offset:4px}footer{font-size:14px}
@media(max-width:760px){section{grid-template-columns:1fr}article p{min-height:0}}
</style>
<header><h1>Copper Vale</h1><select aria-label="Edition and sheet">""" + "".join(options) + """</select></header>
<p>Same terrain, scale and lettering on each pair. Select a map for the full-size sheet.</p>
<main>""" + "".join(sections) + """</main>
<footer>Operator proofs · Synthetic geography · Review pending<a href="evidence.json">Factory evidence</a></footer>
<script>
const menu=document.querySelector('select');
function display(){document.querySelectorAll('section').forEach((s,i)=>s.hidden=i!==menu.selectedIndex)}
menu.addEventListener('change',display);display();
</script></html>"""


def produce(jobs, prefix, page):
    parent = WORKSPACE / "runs"
    parent.mkdir(exist_ok=True)
    root = Path(mkdtemp(dir=parent, prefix=prefix))
    print(root, flush=True)
    briefs, specs = zip(*jobs, strict=True)
    save(root / "plan.json", list(briefs))
    factory = Factory(root / "registry")
    records = []
    for brief, spec in zip(briefs, specs, strict=True):
        records.append(_baseline(factory, brief, spec))
        print(brief["id"], flush=True)
    save(root / "evidence.json", records)
    (root / "index.html").write_text(page(briefs, records), encoding="utf-8")


if __name__ == "__main__":
    produce(plans(), "s13-layout-proofs-", gallery)
