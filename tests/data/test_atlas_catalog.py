"""Producer catalog integrity and registration of a new ordinary synthetic source."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import contracts
from chart_chandler.contracts import ROOT, digest_bytes


class AtlasCatalogTests(TestCase):
    def test_invalid_registrations_fail_before_any_data_is_opened(self):
        from chart_chandler.data.catalog import load_catalog

        with TemporaryDirectory() as folder:
            path = Path(folder) / "catalog.json"
            for field, bad in (
                ("version", "atlas-catalog-0"), ("projected_crs", "EPSG:4326"),
                ("unregistered", True), ("scales", [30000, 20000]),
                ("render_scales", [20000, 20000]), ("render_scales", [19000]),
                ("frames.series.frame_pt", [True, 468]), ("frames.overview.max_pages", 2),
                ("sources.copper-vale.file", "../copper-vale.geojson"),
                ("sources.copper-vale.file", "juniper-wash.geojson"),
                ("sources.copper-vale.group", "external"), ("sources.copper-vale.title", " "),
                ("sources.copper-vale.sha256", "f"*63), ("sources.copper-vale.sheets", 7),
                ("sources.copper-vale.scale", 50000), ("sources.copper-vale.sheets", True),
                ("profiles.atlas-ink-v1.palette.route", "#FFFFFF"),
                ("profiles.atlas-heath-v1.alternative", {}),
                ("profiles.atlas-survey-v1.alternative.land", "yellow"),
                ("trials.copper-vale-crossings.sheet", 3),
                ("trials.copper-vale-crossings.source", "juniper-wash"),
                ("trials.copper-vale-crossings.scale", 11000),
            ):
                with self.subTest(field=field, bad=bad):
                    catalog = load_catalog()
                    record = catalog
                    *keys, name = field.split(".")
                    for key in keys:
                        record = record[key]
                    record[name] = bad
                    path.write_text(json.dumps(catalog))
                    with self.assertRaises(ValueError):
                        load_catalog(path)
            path.write_text('{"sources":{"ridge":1,"ridge":2}}')
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                load_catalog(path)

    def test_every_registered_default_matches_the_pinned_fixture(self):
        from chart_chandler.data.atlas import inventory, read
        from chart_chandler.data.catalog import PROJECTED_CRS, SOURCES
        from chart_chandler.design.atlas import layout, standard_layout

        for slug, source in SOURCES.items():
            with self.subTest(source=slug):
                data = json.loads(read(slug, ROOT))
                extent = inventory(data)[1]
                series = layout(data, extent)
                self.assertEqual(series["crs"], PROJECTED_CRS)
                self.assertEqual(len(series["pages"]), source["sheets"])
                self.assertEqual({page["scale"] for page in series["pages"]}, {source["scale"]})
                uri = "fixtures/" + source["file"]
                if source["group"] == "standard":
                    self.assertEqual(standard_layout(data, extent, uri), series)
                    with patch.dict(source, sheets=source["sheets"] + 1), self.assertRaises(ValueError):
                        standard_layout(data, extent, uri)
                else:
                    with self.assertRaises(ValueError):
                        standard_layout(data, extent, uri)

    def test_register_an_ordinary_source_without_an_experiment(self):
        from chart_chandler.data.catalog import load_catalog
        from chart_chandler.design.registry import briefs

        # Start an isolated worker with just one new registration and fixture.
        # No change to the historical schemas, trials, code or oracle files.
        with TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(ROOT / "spec", root / "spec")
            (root / "fixtures").mkdir()
            catalog = load_catalog()
            original = catalog["sources"]["copper-vale"]
            raw = (ROOT / "fixtures" / original["file"]).read_bytes().replace(b"Mill Gate", b"Red Barn")
            self.assertNotEqual(digest_bytes(raw), original["sha256"])
            new = dict(original, file="red-valley.geojson", title="Red Valley", sha256=digest_bytes(raw))
            (root / "fixtures" / new["file"]).write_bytes(raw)
            catalog["sources"]["red-valley"] = new
            (root / "spec/atlas-catalog.json").write_text(json.dumps(catalog))
            result = subprocess.run([sys.executable, __file__, folder], check=True, text=True,
                                    stdout=subprocess.PIPE, timeout=30,
                                    env=os.environ | {"PYTHONPATH": str(ROOT / "services/factory")})
            self.assertEqual(json.loads(result.stdout), {
                "title": new["title"], "sha256": new["sha256"], "sheets": new["sheets"],
                "briefs": briefs(), "planned": ["print", "web"],
            })


if __name__ == "__main__":
    contracts.ROOT = Path(sys.argv[1])
    from chart_chandler.data import snapshot
    from chart_chandler.data.atlas import draft
    from chart_chandler.design.atlas import standard_layout
    from chart_chandler.design.registry import briefs
    from chart_chandler.intake import propose
    from chart_chandler.intake.bridge import drafts

    spec = draft("red-valley", "print")
    source, data = snapshot(spec)
    plan = standard_layout(json.loads(data), source["extent"], source["source"]["uri"])
    answers = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
    answers["geography"] = {"source": "red-valley"}
    planned = drafts(propose(answers))
    for sibling in planned:
        snapshot(sibling)
    print(json.dumps(dict(title=spec["title"], sha256=source["source"]["sha256"],
                          sheets=len(plan["pages"]), briefs=briefs(),
                          planned=[sibling["medium"] for sibling in planned])))
