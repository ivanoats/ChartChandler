"""Build a private offline comparison from the independently checked trial ledger."""
import argparse
from contextlib import closing
from html import escape
import json
from pathlib import Path
import sqlite3

from ..contracts import ROOT, digest, digest_bytes
from ..data.atlas import read
from ..evaluate import agent_screen
from ..evaluate.agent_trials import _stage
from .local_trials import _read, _write


STYLE = """
*{box-sizing:border-box}body{max-width:1060px;margin:auto;padding:2rem;background:#f8f7f0;
color:#173134;font:16px/1.5 system-ui}h1,h2{font:normal 2.25rem Georgia,serif;margin:.5em 0}
h2{font-size:1.65rem}small{letter-spacing:.09em;text-transform:uppercase;color:#466463}
p{max-width:84ch}a{color:#075b66;text-underline-offset:.18em}article{border-top:1px solid #a2b9b4;padding:1rem 0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:2rem}img{width:100%;max-height:440px;object-fit:contain;
object-position:left top}figure{margin:0}figcaption,summary{font-weight:600;margin:.5rem 0}summary{cursor:pointer}
ul{padding-left:1.2em}li{margin-bottom:.45rem}details{padding:.5rem 0}
table{border-collapse:collapse;width:100%;max-width:38rem}th,td{text-align:left;padding:.4rem .2rem;
border-bottom:1px solid #a2b9b4}@media(max-width:680px){body{padding:1rem}.grid{grid-template-columns:1fr;gap:1rem}}
"""


def _detail(row, root, db):
    evidence = row.get("evidence", {})
    selected = evidence.get("selected_attempt")
    elapsed = "untimed" if row["seconds"] is None else f'{row["seconds"]:.1f} s'
    caption = "Rules" if row["condition"] == "rules" else "Local model"
    title = f'{caption} · {elapsed}'
    if selected is None:
        return None, f'<p>{title} · {escape(row["outcome"])} · no selected PDF</p>'
    attempts = evidence["attempts"]
    job = row["job"]
    done = json.loads(db.execute("SELECT done FROM jobs WHERE id=?", (job,)).fetchone()[0])
    base = root / "ledger" / job / "attempts"

    def stage(name, i):
        key = name if i == len(attempts)-1 else f"{name}-{i}"
        return _stage(base, done, key, row["spec_sha256"])

    art = stage("render", selected)
    path = escape(art.relative_to(root).as_posix())
    pdf = digest_bytes((art / "atlas.pdf").read_bytes())
    if pdf != attempts[selected]["pdf_sha256"]:
        raise ValueError("Selected PDF changed")
    obstructions = attempts[selected]["faults"]
    slug = _read(root / "ledger" / job / "spec.json")["reviewed_proposal"]["answers"]["geography"]["source"]
    names = {f["id"]: f["properties"]["name"] for f in json.loads(read(slug, ROOT))["features"]
             if f["properties"]["kind"] == "stop"}
    marks = ", ".join(f"sheet {sheet} · {escape(names.get(key, key))}" for sheet, _, keys in obstructions for key in keys)
    pages = " · ".join(f'<a href="{path}/page-{i:02}.png">Sheet {i}</a>' for i in (1, 2))
    result = (f'<figure><figcaption>{title}</figcaption><a href="{path}/atlas.pdf">'
              f'<img src="{path}/page-01.png" alt="{caption} first sheet"></a>'
              f'<p><a href="{path}/atlas.pdf">Open PDF</a> · {pages}</p>'
              f'<p>Selected attempt {selected} · Repairs tried {len(attempts)-1}. '
              f'{len(obstructions)} measured issues remain.</p>')
    if marks:
        result += f'<p>{marks}</p>'
    if row["condition"] == agent_screen.LOCAL:
        notes = []
        for i in range(len(attempts)):
            record = _read(stage("choice", i) / "agent-run.json")
            for finding in record["findings"]:
                target = finding["feature"] or finding["verdict"]
                target = names.get(target, target)
                notes.append(escape(f'Attempt {i}, sheet {finding["sheet"]} · {target} · '
                                    f'{finding["severity"]} · {finding["observation"]}'))
            if move := record["decision"]:
                notes.append(escape(f'Attempt {i} · {move["action"]} · {move["reason"]}'))
        result += ('<details><summary>Model observations and choices</summary><ul>' +
                   ''.join(f"<li>{text}</li>" for text in notes) + '</ul></details>')
    return pdf, result + "</figure>"


def _comparison(report, counts):
    if "placement_pairs" not in report:
        return ""
    rows = []
    for pair in report["placement_pairs"]:
        arm = "Rules" if pair["condition"] == "rules" else "Local model"
        change = pair["delta_stream_faults"]
        delta = ("Incomplete" if change is None else "Unchanged" if change == 0 else
                 f"{abs(change)} fewer" if change < 0 else f"{change} more")
        rows.append(f'<tr><td>{escape(pair["case"].capitalize())} · {pair["repeat"]}</td>'
                    f'<td>{arm}</td><td>{delta}</td></tr>')
    return f"""<h2>Stream visibility</h2>
<p>Each row compares stream-aware placement with ordinary placement on the same route.
We count names covering more than one type size of stream on the selected sheets.</p>
<table><thead><tr><th>Case · run</th><th>Method</th><th>Obstructions</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>Feature identification</h2>
<p>The critic saw {counts.get('sheets_with_targets', 0)} sheets with measured targets and
{counts.get('sheets_without_targets', 0)} without. It identified {counts.get('critic_hits', 0)}
of {counts.get('critic_targets', 0)} measured targets. It picked a different feature on
{counts.get('wrong_targets', 0)} sheets and raised a concern on {counts.get('false_alarms', 0)}
sheets with no measured target. Each sheet allows one finding. These probes do not measure every design issue.</p>"""


def render(report, root):
    study = "Alder Fork and Basalt Brook" if "placement_pairs" in report else "Juniper Wash"
    entries = []
    identical = 0
    uri = (root / "ledger/jobs.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = report["observations"]
        for control, local in zip(rows[::2], rows[1::2], strict=True):
            left, before = _detail(control, root, db)
            right, after = _detail(local, root, db)
            comparison = "Incomplete pair"
            if left and right:
                identical += int(left == right)
                comparison = "Identical PDFs" if left == right else "Different PDF bytes"
            case = local["case"]
            if "placement_pairs" in report:
                name = {"fork": "Alder Fork", "brook": "Basalt Brook"}[case.removesuffix("-reference")]
                title = name + (" · Ordinary placement" if case.endswith("-reference") else " · Stream clearance")
            else:
                title = case.capitalize()
            entries.append(f'<article><h2>{escape(title)} · repeat {local["repeat"]}'
                           f' · {comparison}</h2><div class="grid">{before}{after}</div></article>')
    arm = report["by_condition"][agent_screen.LOCAL]
    counts = arm["measured_counts"]
    hits = counts.get("faults_found", 0) - counts.get("automatic_hits", 0)
    def seconds(key):
        mean = report["by_condition"][key]["mean_timed_seconds"]
        return f"{mean:.1f} s" if mean is not None else "untimed"

    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'">
<title>{study} · Local trials</title><style>{STYLE}</style>
<small>ChartChandler · {study} · Synthetic print trials</small>
<h1>Rules compared with {escape(report['model']['name'])}</h1>
<p>{report['paired']} of {len(entries)} pairs had two selected maps. {identical} pairs had identical PDFs.
Across {counts.get('sheets_reviewed', 0)} sheet reviews, the critic matched {hits} measured issues.
It abstained on {counts.get('sheets_abstained', 0)} sheets. Reviews include discarded attempts.
We compare unresolved issues only when both jobs selected a map from the same draft.
Jobs without a selection remain in the coverage totals.</p>
<p>The evaluator flags overlapping names and any label covering a stretch of stream longer than its type size.
We count a finding only when the sheet and feature ID match. Model comments are unverified.
Average recorded time was {seconds("rules")} with rules and {seconds(agent_screen.LOCAL)} with capture and replay.
Provider fees were $0. No map is approved.</p>
<p><a href="report.json">Independent measurements</a> · <a href="proposal.json">Trial proposal</a></p>
{_comparison(report, counts)}
{''.join(entries)}</html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    root = parser.parse_args().directory.resolve()
    proposal = _read(root / "proposal.json")
    if digest(proposal) != _read(root / "consent.json")["proposal_sha256"]:
        raise ValueError("Trial proposal changed")
    report = agent_screen.score(_read(root / "schedule.json"), root / "ledger",
                                _read(root / "activity.json"), proposal=proposal)
    html = render(report, root)
    _write(root / "report.json", report)
    destination = root / "index.html"
    if destination.is_symlink():
        raise ValueError("Expected a local report destination")
    destination.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
