"""Local matched comparisons outside the blinded pilot, using one non-study route."""
from itertools import product
import json
from pathlib import Path

from chart_chandler.contracts import digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.pilot_schedule import TREATMENTS
from scripts.pilot_layouts import produce


def plans():
    for profile, needs in (("survey", ["water"]), ("heath", ["woodland"]), ("ink", ["woodland", "monochrome"])):
        for pipe, inks, symbols in product(*TREATMENTS.values()):
            request = dict(audience="Day walkers", purpose="Follow the route between stops",
                           geography=dict(source="copper-vale"), page_budget=1, medium="print",
                           needs=["paper", *needs], imprint="neutral", layout="overview",
                           composition="folio", edition="field", pipeline=pipe, inks=inks, symbols=symbols)
            proposal = propose(request)
            spec, = drafts(proposal)
            design = proposal["design"]
            if (design["family"] != "overview" or design["scale"] != 25000 or design["page_count"] != 1
                    or spec["limits"]["max_cost_usd"] != 0 or design["profile_id"] != f"atlas-{profile}-v1"):
                raise ValueError("Unexpected proof scope")
            yield dict(id=f"{profile}-{pipe}-{inks}-{symbols}", request=request,
                       spec_sha256=digest(spec), limits=spec["limits"], scale=design["scale"], pages=1), spec


def gallery(briefs, records):
    items = {}
    for brief, row in zip(briefs, records, strict=True):
        if row["brief"] != brief["id"] or row["binding"]["spec_sha256"] != brief["spec_sha256"]:
            raise ValueError("Comparison has mismatched evidence")
        folder = "registry/{job_id}/attempts/{attempt_id}/artifacts/".format(**row["binding"])
        items[row["brief"]] = folder
    if len(items) != 24:
        raise ValueError("Incomplete comparison")
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    return template.replace("__FOLDERS__", json.dumps(items, sort_keys=True).replace("<", r"\u003c"))


if __name__ == "__main__":
    produce(plans(), "s13-pipeline-proofs-", gallery)
