"""Private operator summary. Public task pages never link back here."""
from html import escape


def html(protocol, records, controls):
    sets = {}
    trials = []
    for brief, record in zip(protocol["briefs"], records, strict=True):
        hashes = tuple(record["binding"]["artifacts"][name] for name in record["sheets"])
        group = sets.setdefault(hashes, chr(65 + len(sets)))
        source = brief["sources"][0]["uri"].split("/")[-1].split(".")[0].replace("-", " ").title()
        href = "registry/{job_id}/attempts/{attempt_id}/artifacts/atlas.pdf".format(**record["binding"])
        trials.append(f"""<tr><td>{escape(brief['id'])}</td><td>{escape(brief['family'].title())}</td>
<td><a href="{escape(href)}">{escape(source)} ↗</a></td><td>1:{brief['scale']:,}</td>
<td>{len(hashes)}</td><td>{group}</td><td>{len(record['attempts'])}</td>
<td>{record['elapsed_seconds']:.1f} s</td></tr>""")
    navigation = "".join(f'<a href="../decks/{i:02}/index.html">Order {i:02} ↗</a>' for i in range(1, 5))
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
    total = sum(len(r["attempts"]) for r in records)
    sheets = sum(len(r["sheets"]) for r in records)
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
<p>Inspect four randomized orders of the same twelve print tasks. Each deck hides the answer key and production records.
No one participated and these previews collect no responses.</p>
<nav>{navigation}</nav>
<h2>Factory run</h2>
<p>{total} attempts produced {sheets} final sheet presentations across {len(sets)} distinct map sets.
Repeated maps share a letter. Open a place name for its PDF. Reader familiarity could affect repeat tasks.</p>
<p><strong>Pending human review.</strong> The deterministic baseline passed its measured checks. Model conditions and
professional references were unavailable. No comparison or release was authorized.</p>
<div tabindex="0"><table class="jobs"><thead><tr><th>Brief</th><th>Task</th><th>PDF</th><th>Scale</th>
<th>Sheets</th><th>Set</th><th>Attempts</th><th>Worker</th></tr></thead><tbody>{''.join(trials)}</tbody></table></div>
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
