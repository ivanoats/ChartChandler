"""Offline proposal-to-repair trial on three synthetic requests in a fresh test registry."""
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.intake.review import html
from chart_chandler.workflow import Factory

TEST_IDENTITY = "TEST DOUBLE · synthetic benchmark only"


def require(value, message):
    if not value:
        raise ValueError(message)


def run(factory, spec, proposal, *, interrupt=False):
    entry = factory.store.create(spec)
    approval = factory.authority.approve(entry["id"], digest(spec), TEST_IDENTITY)
    job = factory.enqueue(approval["id"])
    if interrupt:
        # Stop after the SQLite transaction that preserves the full first attempt.
        command = """
import os, sys
from pathlib import Path
from chart_chandler.workflow import Factory
worker = Factory(Path(sys.argv[1]), lease_seconds=1)
schedule = worker.jobs._schedule_repair
def crash(*args):
    schedule(*args)
    os._exit(42)
worker.jobs._schedule_repair = crash
worker.work(sys.argv[2])
"""
        child = subprocess.run([sys.executable, "-c", command, str(factory.jobs.runs), job], timeout=120)
        require(child.returncode == 42, "Expected interruption after scheduling a repair")
        time.sleep(1.1)
    result = factory.work(job)
    print(spec["title"], spec["medium"], job, result["state"], result["repairs"], flush=True)
    require(result["state"] == "BLOCKED" and "evidence" in result["outputs"], "Incomplete job")

    def read(stage, name):
        return json.loads(factory.jobs.artifact(job, stage, name + ".json"))

    atlas = read("design", "atlas")
    require(atlas["proposal"]["proposal_sha256"] == digest(proposal), "Unbound proposal")
    require(approval["spec_sha256"] == digest(spec), "Wrong draft")
    attempts = []
    for i in range(len(result.get("decisions", []))+1):
        suffix = "" if i == len(result.get("decisions", [])) else f"-{i}"
        render = "render"+suffix
        candidate = read("candidate"+suffix, "candidate-manifest")
        report = read("evidence"+suffix, "qa-report")
        original = read("evaluate"+suffix, "evaluation")
        manifest = read(render, "run")
        require(report["candidate_hash"] == digest(candidate)
                and candidate["approved_spec_hash"] == digest(spec)
                and manifest["approval_sha256"] == digest(approval)
                and atlas == read(render, "atlas"), "Changed candidate, frames or approval")
        for item in candidate["artifacts"]:
            raw = factory.jobs.artifact(job, render, item["path"])
            require(sha256(raw).hexdigest() == item["sha256"], "Changed artifact")
        checks = {c["id"]: c["verdict"] for c in report["checks"]}
        expected = {k:"pass" for k in spec["acceptance_checks"]}
        expected.update({"RUN-01":"unverified","VIS-01":"unverified"})
        if suffix:
            expected["LBL-01"] = "fail"
        require(checks == expected == {c["id"]:c["verdict"] for c in original["checks"]},
                f"Unexpected QA in {job} {suffix} {checks}")
        label, = [c for c in original["checks"] if c["id"] == "LBL-01"]
        attempts.append(dict(placement=manifest["versions"]["placement"], labels=label["observation"],
                             candidate=digest(candidate), qa=digest(report), products=manifest["sha256"],
                             render=result["outputs"][render], evidence=result["outputs"]["evidence"+suffix]))
    return dict(job=job, spec_sha256=digest(spec), atlas_sha256=digest(atlas), attempts=attempts,
                interrupted=interrupt, decisions=result.get("decisions", []))


def section(name, proposal, pair):
    d = proposal["design"]
    count = d["page_count"]
    title = proposal["answers"]["geography"]["source"].replace("-", " ").title()
    out = [f'<section><h2>{title} · 1:{d["scale"]:,}</h2>',
           f'<p>{escape(proposal["answers"]["purpose"])}</p>',
           f'<p>{count} of {proposal["answers"]["page_budget"]} sheets · {d["label_pt"]} pt reference labels · '
           f'<a href="{name}.html">Design proposal</a></p>']
    for medium in ("print","web"):
        record = pair[medium]
        out.append(f'<details><summary>{medium.capitalize()} · {len(record["attempts"])} attempts</summary>'
                   f'<a href="{record["job"]}/spec.json">Reviewed test MapSpec</a>')
        for n, a in enumerate(record["attempts"],1):
            file = "atlas.pdf" if medium == "print" else "index.html"
            out.append(f'<p><a href="{a["render"]}/{file}">{n}. {a["placement"].capitalize()}</a> · '
                       f'<a href="{a["evidence"]}/qa-report.json">QA</a> · {escape(a["labels"])}</p>')
        out.append('</details>')
    printed = pair["print"]["attempts"]
    for sheet in range(1,count+1):
        out.append(f'<h3>Sheet {sheet}</h3><div class="pair">')
        for label, a in ([("Original", printed[0]),("Repaired", printed[-1])] if len(printed)>1
                         else [("First pass", printed[0])]):
            path = f'{a["render"]}/page-{sheet:02}.png'
            out.append(f'<figure><figcaption>{label} · {a["placement"]}</figcaption>'
                       f'<a href="{path}"><img src="{path}" alt="{title} · sheet {sheet} · {label}"></a></figure>')
        out.append('</div>')
    return "".join(out)+"</section>"


def main():
    (ROOT/"runs").mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="proposal-trials-"))
    print(root, flush=True)
    factory = Factory(root)
    report, sections = {}, []
    for name in ("workshop","trail-class","tree-cover"):
        proposal = propose(json.loads((ROOT/f"examples/intake/{name}.json").read_bytes()))
        save(root/f"{name}.json", proposal)
        (root/f"{name}.html").write_text(html(proposal))
        pair = {}
        for spec in drafts(proposal):
            medium = spec["medium"]
            pair[medium] = run(factory, spec, proposal)
            if name == "trail-class" and medium == "print":
                recovered = run(factory, spec, proposal, interrupt=True)
                require([a["products"] for a in recovered["attempts"]] ==
                        [a["products"] for a in pair[medium]["attempts"]], "Changed products after restart")
                pair["recovered"] = recovered
        require(pair["print"]["atlas_sha256"] == pair["web"]["atlas_sha256"], "Different frame plans")
        report[name] = pair
        sections.append(section(name, proposal, pair))
    save(root/"trials.json", report)
    (root/"index.html").write_text("""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Repair review · Chart Chandler</title>
<style>body{max-width:1180px;margin:auto;padding:3vw;color:#193b30;background:#faf9f3;font:16px/1.55 system-ui}
h1,h2,h3{font:normal clamp(1.6rem,4vw,3rem)/1.15 Georgia,serif;margin-bottom:.4em}
h2{font-size:2rem}h3{font-size:1.4rem}a{color:#834020}summary{cursor:pointer;font-weight:600}
section{border-top:2px solid;margin:2rem auto}details{border-bottom:1px solid #bbc8bc;padding:.6rem 0}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:1rem}
figure{margin:0}figcaption{padding-bottom:.5rem;font-weight:600}img{width:100%;display:block}</style>
<main><b>Chart Chandler &nbsp; / &nbsp; Synthetic trials</b><h1>Review the label repairs</h1>
<p>Open either medium for the original files and independent checks. Select a sheet to inspect it at full size.</p>
<p>Test approvals only. Human review remains open. <a href="trials.json">Evidence and repeatability</a></p>
""" + "".join(sections) + "</main></html>")
    print(root/"index.html")


if __name__ == "__main__":
    main()
