"""Run two matched, rules-only print comparisons in a temporary synthetic registry."""
from html import escape
from pathlib import Path
import tempfile

from chart_chandler.contracts import ROOT, digest_bytes, save
from chart_chandler.evaluate import atlas
from chart_chandler.evaluate.agent_screen import protocol
from chart_chandler.evaluate.network_clearance import measure
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory
from proposal_trials import require, run


def proof(factory, proposal):
    spec, = drafts(proposal, version="0.2")
    trial = run(factory, spec, proposal)
    last = trial["attempts"][-1]
    root = factory.jobs.runs
    source = root / factory.jobs.status(trial["job"])["outputs"]["source"]
    art = root / last["render"]
    controls = atlas.controls(spec, art, source)
    sheets = atlas.layout(spec, art, len(controls))
    require(digest_bytes((art / "atlas.pdf").read_bytes()) == last["products"]["atlas.pdf"], "Changed PDF")
    return dict(trial=trial, render=last["render"], evidence=last["evidence"],
                sheets=[measure(s, c) for s, c in zip(sheets, controls, strict=True)])


def sheet_panel(title, name, record, row):
    path = record["render"]
    page = row["page"]
    src = f'{path}/page-{page:02}.png'
    return f"""<figure>
<h4>{escape(name)}</h4>
<a href="{src}"><img loading="lazy" src="{src}" alt="{escape(title)} · {escape(name)} · sheet {page}"></a>
<figcaption>
{row['road_hits']} road and {row['stream_hits']} stream overlaps<br>
Leaders · {row['leaders']} · {row['leader_total_pt']:.1f} pt total · {row['leader_max_pt']:.1f} pt longest<br>
Crossings outside dots · {row['road_outside_dot']} road · {row['stream_outside_dot']} stream<br>
<a href="{path}/atlas.pdf">Print PDF</a> · <a href="{record['evidence']}/qa-report.json">Checks</a>
</figcaption></figure>"""


def comparison(title, pair):
    parts = [f"<article><h2>{escape(title)}</h2>"]
    for rows in zip(*(item["sheets"] for item in pair.values()), strict=True):
        require(len({r["page"] for r in rows}) == 1, "Unmatched pages")
        parts.append(f'<h3>Sheet {rows[0]["page"]}</h3><section>')
        for (name, record), row in zip(pair.items(), rows, strict=True):
            parts.append(sheet_panel(title, name, record, row))
        parts.append("</section>")
    return "".join(parts) + "</article>"


def main():
    (ROOT / "runs").mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=ROOT / "runs", prefix="clearance-"))
    print(root, flush=True)
    factory = Factory(root)
    tasks, pin = protocol(fresh=True)
    report, sections = {}, []
    for case, request in tasks["maps"].items():
        if not request.get("stream_clearance"):
            continue
        before = propose(request)
        after = propose(dict(request, road_clearance=True))
        design = before["design"]
        require(design | dict(reasons=after["design"]["reasons"]) == after["design"], "Different map designs")
        pair = {"Streams": proof(factory, before), "Roads and streams": proof(factory, after)}
        report[case] = pair
        title = request["geography"]["source"].replace("-", " ").title()
        sections.append(comparison(f'{title} · 1:{design["scale"]:,} · {design["label_pt"]} pt', pair))
    save(root / "measurements.json", dict(source_protocol_sha256=pin, maps=report))
    (root / "index.html").write_text("""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Road and stream visibility</title>
<style>
body{max-width:1140px;margin:auto;padding:1rem;color:#143f3c;background:#faf8f1;font:16px/1.55 system-ui}
h1,h2{font:normal 2.2rem Georgia,serif}h2{font-size:1.8rem}h4{margin:0 0 .5rem}p{max-width:76ch}
article{border-top:1px solid #92aca1;margin:2rem 0}a{color:#075e67;text-underline-offset:.2em}
section{display:grid;grid-template-columns:1fr 1fr;gap:1.5rem}
figure{margin:0}img{width:100%;display:block}figcaption{margin-top:.6rem}
@media(max-width:650px){section{grid-template-columns:1fr}}
</style><h1>Road and stream visibility</h1>
<p>Follow the road past each stop. Can you connect the names to the right symbols?
Select a sheet to inspect it at full resolution. These synthetic drafts await human review.</p>
<p>Overlaps count name bounds touching a road or stream centerline. Crossings count leader contacts
beyond the stop dot. Full leader lengths include the segment under the symbol.
<a href="measurements.json">Measurements and file hashes</a></p>""" + "".join(sections) + "</html>")


if __name__ == "__main__":
    main()
