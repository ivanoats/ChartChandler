"""Exercise two fixed synthetic briefs with and without joint clearance. No live calls."""
import json
from pathlib import Path
from tempfile import mkdtemp

from chart_chandler.agents import design
from chart_chandler.contracts import ROOT, save
from chart_chandler.evaluate import atlas, network_clearance
from chart_chandler.intake import propose
from chart_chandler.renderers.print import design_board
from chart_chandler.runner.review_inputs import verified
from chart_chandler.workflow import Factory
from proposal_trials import require, run


def proof(factory, row):
    spec = row["spec"]
    trial = run(factory, spec, propose(spec["reviewed_proposal"]["answers"]))
    with factory.jobs.snapshot() as db:
        current = verified(factory, trial["job"], db)
    inputs = current["inputs"]
    controls = atlas.controls(spec, inputs["render"], inputs["source"])
    sheets = atlas.layout(spec, inputs["render"], len(controls))
    metrics = [network_clearance.measure(s, c) for s, c in zip(sheets, controls, strict=True)]
    geo = next(c["observation"] for c in current["original"]["checks"] if c["id"] == "GEO-02")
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
