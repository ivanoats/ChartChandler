"""Exercise the saved-trial interface in a fresh scratch directory using only local rules."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

from chart_chandler.agents.brief import draft
from chart_chandler.contracts import digest, save
from chart_chandler.evaluate import agent_trials
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import Factory


def rehearse(root):
    root.mkdir()
    oracle, _ = agent_trials.protocol()
    trial = agent_trials.template()
    row = trial["rows"][0]
    trial["rows"] = [row]
    for key, case in oracle["briefs"].items():
        row["briefs"][key] = draft(case["text"], root / "briefs")
    factory = Factory(root)
    for key, requirements in oracle["maps"].items():
        start = monotonic()
        spec = drafts(propose(requirements))[0]
        entry = factory.store.create(spec)
        grant = factory.authority.approve(entry["id"], digest(spec), "TEST DOUBLE · synthetic rehearsal")
        job = factory.enqueue(grant["id"])
        status = factory.work(job)
        if "evaluate" not in status["outputs"]:
            raise RuntimeError(f"Incomplete {key} job {job}")
        row["maps"][key].update(job=job, seconds=monotonic() - start)
    save(root / "trials.json", trial)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="New scratch directory")
    rehearse(parser.parse_args().root)
