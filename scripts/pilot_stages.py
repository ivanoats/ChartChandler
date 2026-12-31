"""Matched operator proofs for the three S13 production stages on a public fixture."""
from itertools import product
import json
from pathlib import Path

from chart_chandler.contracts import digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.pilot_schedule import STAGES
from scripts.pilot_layouts import produce


def plans():
    for family, engine, pages in (("overview", "reportlab", 1), ("series", "press", 2)):
        for choices in product(*STAGES.values()):
            request = dict(audience="Day walkers", purpose="Follow the route between stops",
                           geography=dict(source="copper-vale"), page_budget=pages, medium="print",
                           needs=["paper", "water"], imprint="neutral", layout=family,
                           composition="folio", edition="field", pipeline=engine, inks="alternative",
                           symbols="diamond", **dict(zip(STAGES, choices, strict=True)))
            proposal = propose(request)
            spec, = drafts(proposal)
            design = proposal["design"]
            if (design["family"] != family or design["page_count"] != pages
                    or spec["limits"]["max_cost_usd"] or design["profile_id"] != "atlas-survey-v1"):
                raise ValueError("Unexpected proof scope")
            yield dict(id="-".join((family, *choices)), request=request, spec_sha256=digest(spec),
                       limits=spec["limits"], scale=design["scale"], pages=pages), spec


def gallery(briefs, records):
    items = {}
    originals = {}
    for brief, row in zip(briefs, records, strict=True):
        if row["brief"] != brief["id"] or row["binding"]["spec_sha256"] != brief["spec_sha256"]:
            raise ValueError("Comparison has mismatched evidence")
        # Changing the rasterizer cannot change the vector artwork or repair outcome.
        key = brief["id"].rsplit("-", 1)[0]
        source = (row["binding"]["artifacts"]["atlas.pdf"], len(row["attempts"]))
        if originals.setdefault(key, source) != source:
            raise ValueError("Raster comparison changed the PDF or placement attempt")
        folder = "registry/{job_id}/attempts/{attempt_id}/artifacts/".format(**row["binding"])
        items[row["brief"]] = dict(folder=folder, scale=brief["scale"], attempts=len(row["attempts"]))
    if len(items) != 16 or len(originals) != 8:
        raise ValueError("Incomplete comparison")
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    return template.replace("__PROOFS__", json.dumps(items, sort_keys=True).replace("<", r"\u003c"))


if __name__ == "__main__":
    produce(plans(), "s13-stage-proofs-", gallery)
