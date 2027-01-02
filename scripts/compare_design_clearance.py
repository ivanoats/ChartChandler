"""Run from the project root with python scripts/compare_design_clearance.py. No live calls."""
import json
from pathlib import Path
from tempfile import mkdtemp

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, digest, save
from chart_chandler.evaluate import atlas, network_clearance
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.renderers.print import design_board
from chart_chandler.runner.review_inputs import verified
from chart_chandler.workflow import Factory, stages

if __package__:
    from scripts.proposal_trials import require, run
else:
    from proposal_trials import require, run


def measurements(spec, paths):
    controls = atlas.controls(spec, paths["render"], paths["source"])
    sheets = atlas.layout(spec, paths["render"], len(controls))
    return [network_clearance.measure(s, c) for s, c in zip(sheets, controls, strict=True)]


def control(folder, joint):
    """First print only. No repair, production registry, advisory grant or claim of passing QA."""
    answers = joint["reviewed_proposal"]["answers"].copy()
    del answers["stream_clearance"], answers["road_clearance"]
    options = drafts(propose(answers), version="0.2")
    require(len(options) == 1 and answers["lettering"] == "classic", "Expected one classic control")
    spec = options[0]
    for key in ("style", "layers", "sources", "print"):
        require(spec[key] == joint[key], f"Control changed {key}")
    for key in ("scale", "page_count", "frame_pt", "label_pt", "family"):
        require(spec["reviewed_proposal"][key] == joint["reviewed_proposal"][key], f"Different {key}")
    callbacks = stages(dict(hash=digest(spec)))
    paths = {key: folder / key for key in ("source", "design", "render")}
    for key, path in paths.items():
        path.mkdir(parents=True)
        callbacks[key](spec, paths, path)
    save(folder / "control.mapspec.json", spec)
    return dict(edition=answers["edition"], sheets=measurements(spec, paths))


def proof(factory, row):
    spec = row["spec"]
    trial = run(factory, spec, propose(spec["reviewed_proposal"]["answers"]))
    with factory.jobs.snapshot() as db:
        current = verified(factory, trial["job"], db)
    metrics = measurements(spec, current["inputs"])
    checks = {c["id"]: c["observation"] for c in current["original"]["checks"]}
    geo = checks["GEO-02"]
    return dict(trial=trial, treatment=row["treatment"], geography=geo, sheets=metrics)


def series(factory, folder, answers):
    folder.mkdir()
    offer = design.offer(propose(answers), folder / "answers", explore=True)
    require(len(offer["options"]) == 3, "Incomplete offer")
    save(folder / "designs.json", offer)
    design_board.write(offer, folder / "specimens.pdf")
    proofs = [proof(factory, row) for row in offer["options"]]
    diversity = design.compare(factory, offer, [p["trial"]["job"] for p in proofs])
    result = dict(proofs=proofs, diversity=diversity)
    save(folder / "measurements.json", result)
    if answers.get("road_clearance"):
        require(all(len(p["trial"]["attempts"]) == 1 for p in proofs), "Compare first renders only")
        controls = [control(folder / ("control-" + row["recipe"]), row["spec"]) for row in offer["options"]]
        save(folder / "classic-first-prints.json", dict(diagnostic_only=True, controls=controls))
    return proofs


def main():
    (ROOT / "runs").mkdir(exist_ok=True)
    root = Path(mkdtemp(dir=ROOT / "runs", prefix="design-clearance-"))
    print(root, flush=True)
    factory = Factory(root)
    for task in ("crossings", "woodland"):
        answers = json.loads((ROOT / f"examples/agents/{task}.json").read_bytes())
        if "water" not in answers["needs"]:
            answers["needs"].append("water")
        ordinary = series(factory, root / (task + "-ordinary"), answers)
        joint = series(factory, root / (task + "-joint"), dict(answers, stream_clearance=True, road_clearance=True))
        for before, after in zip(ordinary, joint, strict=True):
            # Ordinary designs can use the compositor. Clearance requires classic placement.
            for field in ("edition", "composition", "stop_symbol", "stop_type_pt", "palette", "inks"):
                require(before["treatment"][field] == after["treatment"][field], f"Different {field}")
            print(task, after["treatment"]["edition"], before["geography"], after["geography"])


if __name__ == "__main__":
    main()
