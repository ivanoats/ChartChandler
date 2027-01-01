"""A6 full print comparison. Run explicitly from the project root.

PYTHONPATH=services/factory uv run --project services/factory --locked python -m unittest tests.acceptance.verify_network_matrix

The 16 first attempts include 28 full-resolution sheets. This slow check
runs separately from the small regressions in test_network_clearance.py.
"""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.evaluate import atlas, network_clearance
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts
from chart_chandler.workflow import stages


# Sparse measurements from the PDFs at 73166cf. The key includes the page
# because the same stop can appear on both sides of a sheet join. Values are
# road contacts, stream contacts and margins that were already nonpositive.
# All other names had no contacts and favored their own stop in every test.
EDGES = {"edge", "text"}
CENTERS = {"center", "row1", "row2"}
ALL = EDGES | CENTERS
V3 = {
    ("copper-vale", "series", 14, 1, "Copper Ford"): (1, 0, set()),
    ("copper-vale", "overview", 11, 1, "Copper Ford"): (1, 0, set()),
    ("copper-vale", "overview", 14, 1, "Aspen Terrace"): (0, 1, CENTERS),
    ("copper-vale", "overview", 14, 1, "Quarry Steps"): (0, 0, EDGES),
    ("copper-vale", "overview", 14, 1, "Copper Ford"): (0, 1, ALL),
    ("juniper-wash", "series", 14, 2, "Rim Spur"): (0, 0, ALL - {"row2"}),
    ("juniper-wash", "overview", 11, 1, "Sandstone Bend"): (0, 0, ALL),
    ("juniper-wash", "overview", 11, 1, "Fox Spring"): (0, 1, ALL - {"row2"}),
    ("juniper-wash", "overview", 11, 1, "Raven Ridge"): (0, 0, EDGES),
    ("juniper-wash", "overview", 11, 1, "Rim Spur"): (0, 0, ALL),
    ("juniper-wash", "overview", 14, 1, "Sandstone Bend"): (0, 1, ALL),
    ("juniper-wash", "overview", 14, 1, "Fox Spring"): (0, 1, ALL),
    ("juniper-wash", "overview", 14, 1, "Raven Ridge"): (0, 0, ALL),
    ("juniper-wash", "overview", 14, 1, "Rim Spur"): (0, 0, ALL),
    ("juniper-wash", "overview", 14, 1, "Sage Hollow"): (0, 1, ALL),
    ("juniper-wash", "overview", 14, 1, "Dry Gulch"): (0, 0, {"row1"}),
    ("juniper-wash", "overview", 14, 1, "Mule Creek"): (0, 1, ALL),
    ("alder-fork", "series", 14, 1, "Beech Run"): (0, 1, set()),
    ("alder-fork", "overview", 11, 1, "Beech Run"): (0, 1, ALL),
    ("alder-fork", "overview", 14, 1, "Alder Bend"): (0, 2, {"center", "row2"}),
    ("alder-fork", "overview", 14, 1, "West Shelf"): (0, 3, set()),
    ("alder-fork", "overview", 14, 1, "Beech Run"): (0, 1, ALL),
    ("basalt-brook", "overview", 11, 1, "Fern Steps"): (0, 0, {"row1", "row2"}),
    ("basalt-brook", "overview", 11, 1, "Fern Ford"): (0, 1, CENTERS),
    ("basalt-brook", "overview", 14, 1, "Fern Steps"): (1, 1, ALL),
    ("basalt-brook", "overview", 14, 1, "Fern Ford"): (0, 1, ALL),
}


def render(root, source, layout, size):
    needs = ["paper", "water"] + (["large_type", "monochrome"] if size == 14 else [])
    request = dict(audience="Day hikers", purpose="Trace streams and roads near marked stops.",
                   geography={"source": source}, needs=needs, page_budget=3, layout=layout,
                   stream_clearance=True, road_clearance=True)
    spec, = drafts(propose(request), version="0.2")
    callbacks = stages(dict(hash="a"*64))
    paths = {key: root/key for key in ("source", "design", "render")}
    for key, path in paths.items():
        path.mkdir()
        callbacks[key](spec, paths, path)
    return spec, paths["render"], paths["source"]


class NetworkMatrix(TestCase):
    def check_name(self, key, row):
        roads, streams, allowed = V3.get(key, (0, 0, set()))
        self.assertLessEqual(row["road_crossings"], roads, key)
        self.assertLessEqual(row["stream_crossings"], streams, key)
        self.assertEqual(len(row["contacts"]), row["road_crossings"] + row["stream_crossings"], key)
        self.assertFalse(row["stacked_with"], key)
        margins = dict(edge=row["margin_pt"], text=row["text_margin_pt"], center=row["center_margin_pt"])
        margins.update({f"row{i}": value for i, value in enumerate(row["row_center_margins_pt"], 1)})
        for kind, margin in margins.items():
            if kind not in allowed:
                self.assertGreater(margin, 0, (key, kind))
        if any(value <= 0 for value in margins.values()):
            self.assertGreater(row["leader_pt"], 0, key)
        return roads + streams

    def test_first_attempts_across_network_layouts(self):
        sources = ("copper-vale", "juniper-wash", "alder-fork", "basalt-brook")
        seen = set()
        pages = contacts = 0
        for case in product(sources, ("series", "overview"), (11, 14)):
            with self.subTest(case=case), TemporaryDirectory() as root:
                spec, art, source = render(Path(root), *case)
                versions = atlas.read(art, "run.json")["versions"]
                self.assertEqual((versions["road_clearance"], versions["placement"]), ("4", "preferred"))
                for note in versions.get("stream_clearance_fallback", "").split(","):
                    self.assertTrue(not note or note.endswith(":preferred:limited:best"), note)
                for check in atlas.inspect_atlas(spec, art, source)["checks"]:
                    if check["id"] not in {"VIS-01", "RUN-01"}:
                        self.assertEqual(check["verdict"], "pass", check)
                controls = atlas.controls(spec, art, source)
                sheets = atlas.layout(spec, art, len(controls))
                before = after = 0
                for sheet, control in zip(sheets, controls, strict=True):
                    m = network_clearance.measure(sheet, control)
                    for field in ("water_hits", "water_backings", "water_leaders",
                                  "road_hits", "road_backings", "stream_hits", "stream_backings"):
                        self.assertEqual(m[field], 0, (sheet["page"], field))
                    rows = network_clearance.associations(sheet, control)
                    for name, row in rows.items():
                        key = (*case, sheet["page"], name)
                        before += self.check_name(key, row)
                        seen.add(key)
                    after += m["road_crossings"] + m["stream_crossings"]
                pages += len(sheets)
                contacts += after
                print(*case, f"pt, {len(sheets)} sheets, {before} → {after} contacts", flush=True)
        self.assertEqual((pages, len(seen)), (28, 146))
        self.assertTrue(V3.keys() <= seen, V3.keys()-seen)
        self.assertEqual(sum(roads+streams for roads, streams, _ in V3.values()), 21)
        self.assertLess(contacts, 21)
        print(f"16 first attempts, {pages} sheets, {len(seen)} names, 21 → {contacts} contacts")
