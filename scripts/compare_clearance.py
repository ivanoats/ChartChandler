"""Run two matched, rules-only print comparisons in a temporary synthetic registry."""
from pathlib import Path
import tempfile

from chart_chandler.contracts import ROOT, digest_bytes, save
from chart_chandler.evaluate import atlas
from chart_chandler.evaluate.agent_screen import protocol
from chart_chandler.evaluate.network_clearance import associations, measure
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory
from clearance_view import comparison, detail, document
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
                details=[detail(s, c, associations(s, c)) for s, c in zip(sheets, controls, strict=True)],
                sheets=[measure(s, c) for s, c in zip(sheets, controls, strict=True)])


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
    (root / "index.html").write_text(document(sections), encoding="utf-8")


if __name__ == "__main__":
    main()
