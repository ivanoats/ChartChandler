"""Export only the workshop layout diagrams from the public proposal renderer."""
import argparse
import json
from pathlib import Path

from chart_chandler.intake import propose
from chart_chandler.intake.review import html

site = Path(__file__).resolve().parents[1]
brief = json.loads((site.parents[1] / "examples/intake/workshop.json").read_text())
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--check", action="store_true")
check = parser.parse_args().check

for budget, scale in [(1, 40000), (2, 30000)]:
    proposal = propose({**brief, "page_budget": budget})
    design = proposal["design"]
    if design["scale"] != scale or design["page_count"] != budget:
        raise SystemExit("Workshop result changed. Review the quickstart and map comparison.")
    page = html(proposal)
    diagram = page[page.index("<svg "):page.index("</svg>") + 6]
    diagram = diagram.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1) + "\n"
    path = site / f"public/maps/juniper-{budget}.svg"
    if check:
        if path.read_text() != diagram:
            raise SystemExit(f"Outdated workshop diagram: {path.name}")
    else:
        path.write_text(diagram)
