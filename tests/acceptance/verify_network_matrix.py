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
# Allow a tenth of a print point for small differences in measured geometry.
# Dry Gulch's first row moved from -2.00 to -2.06 pt in v4.
TOLERANCE_PT = .1
V3 = {
    ("copper-vale", "series", 14, 1, "Copper Ford"): (1, 0, {}),
    ("copper-vale", "overview", 11, 1, "Copper Ford"): (1, 0, {}),
    ("copper-vale", "overview", 14, 1, "Aspen Terrace"): (0, 1, dict(center=-5.59, row1=-4.46, row2=-6.91)),
    ("copper-vale", "overview", 14, 1, "Quarry Steps"): (0, 0, dict(edge=-1.76, text=-1.76)),
    ("copper-vale", "overview", 14, 1, "Copper Ford"):
        (0, 1, dict(edge=-5.24, text=-7.17, center=-11.54, row1=-10.64, row2=-12.59)),
    ("juniper-wash", "series", 14, 2, "Rim Spur"):
        (0, 0, dict(edge=-2.24, text=-2.24, center=-21.01, row1=-21.01)),
    ("juniper-wash", "overview", 11, 1, "Sandstone Bend"):
        (0, 0, dict(edge=-13.44, text=-6.41, center=-9.12, row1=-8.79, row2=-9.50)),
    ("juniper-wash", "overview", 11, 1, "Fox Spring"):
        (0, 1, dict(edge=-4.46, text=-4.46, center=-14.37, row1=-14.37)),
    ("juniper-wash", "overview", 11, 1, "Raven Ridge"): (0, 0, dict(edge=-2.00, text=-1.39)),
    ("juniper-wash", "overview", 11, 1, "Rim Spur"):
        (0, 0, dict(edge=-26.19, text=-26.19, center=-28.48, row1=-28.09, row2=-28.82)),
    ("juniper-wash", "overview", 14, 1, "Sandstone Bend"):
        (0, 1, dict(edge=-37.48, text=-45.37, center=-51.04, row1=-49.82, row2=-52.40)),
    ("juniper-wash", "overview", 14, 1, "Fox Spring"):
        (0, 1, dict(edge=-4.12, text=-4.12, center=-4.60, row1=-4.56, row2=-4.63)),
    ("juniper-wash", "overview", 14, 1, "Raven Ridge"):
        (0, 0, dict(edge=-16.96, text=-15.20, center=-7.58, row1=-9.26, row2=-4.53)),
    ("juniper-wash", "overview", 14, 1, "Rim Spur"):
        (0, 0, dict(edge=-26.96, text=-26.96, center=-32.37, row1=-31.31, row2=-33.67)),
    ("juniper-wash", "overview", 14, 1, "Sage Hollow"):
        (0, 1, dict(edge=-15.34, text=-15.34, center=-21.82, row1=-24.11, row2=-25.30)),
    ("juniper-wash", "overview", 14, 1, "Dry Gulch"): (0, 0, dict(row1=-2.00)),
    ("juniper-wash", "overview", 14, 1, "Mule Creek"):
        (0, 1, dict(edge=-11.00, text=-11.00, center=-17.82, row1=-18.66, row2=-20.65)),
    ("alder-fork", "series", 14, 1, "Beech Run"): (0, 1, {}),
    ("alder-fork", "overview", 11, 1, "Beech Run"):
        (0, 1, dict(edge=-13.22, text=-10.27, center=-8.58, row1=-9.92, row2=-7.04)),
    ("alder-fork", "overview", 14, 1, "Alder Bend"): (0, 2, dict(center=-0.44, row2=-1.49)),
    ("alder-fork", "overview", 14, 1, "West Shelf"): (0, 3, {}),
    ("alder-fork", "overview", 14, 1, "Beech Run"):
        (0, 1, dict(edge=-20.16, text=-17.81, center=-15.78, row1=-16.64, row2=-14.76)),
    ("basalt-brook", "overview", 11, 1, "Fern Steps"): (0, 0, dict(row1=-0.64, row2=-0.48)),
    ("basalt-brook", "overview", 11, 1, "Fern Ford"): (0, 1, dict(center=-2.23, row1=-1.89, row2=-2.61)),
    ("basalt-brook", "overview", 14, 1, "Fern Steps"):
        (1, 1, dict(edge=-15.64, text=-15.64, center=-14.59, row1=-15.04, row2=-13.77)),
    ("basalt-brook", "overview", 14, 1, "Fern Ford"):
        (0, 1, dict(edge=-2.12, text=-2.12, center=-4.43, row1=-3.82, row2=-5.14)),
}


# Tighten each v3 bound that improved at 7226a94. Keep the stricter v3
# Dry Gulch row limit even though its first word shifted by 0.06 pt.
JUNIPER = ("juniper-wash", "overview", 14)
V4 = {
    **V3,
    ("copper-vale", "overview", 11, 1, "Copper Ford"): (0, 0, {}),
    ("alder-fork", "overview", 14, 1, "West Shelf"): (0, 1, {}),
    (*JUNIPER, 1, "Sage Hollow"): (0, 0, {}),
    (*JUNIPER, 1, "Mule Creek"): (0, 0, {}),
    (*JUNIPER, 1, "Rim Spur"):
        (0, 0, dict(edge=-26.40, text=-26.40, center=-30.88, row1=-31.22, row2=-31.56)),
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


class NetworkComparison:
    """Shared assertions for the targeted CI case and the full matrix."""

    def check_name(self, key, row):
        roads, streams, prior = V4.get(key, (0, 0, {}))
        self.assertLessEqual(row["road_crossings"], roads, key)
        self.assertLessEqual(row["stream_crossings"], streams, key)
        self.assertEqual(len(row["contacts"]), row["road_crossings"] + row["stream_crossings"], key)
        self.assertFalse(row["stacked_with"], key)
        margins = dict(edge=row["margin_pt"], text=row["text_margin_pt"], center=row["center_margin_pt"])
        margins.update({f"row{i}": value for i, value in enumerate(row["row_center_margins_pt"], 1)})
        for kind, margin in margins.items():
            if kind in prior:
                self.assertGreaterEqual(margin, prior[kind] - TOLERANCE_PT, (key, kind))
            else:
                self.assertGreater(margin, 0, (key, kind))
        if any(value <= 0 for value in margins.values()):
            self.assertGreater(row["leader_pt"], 0, key)
        return roads + streams

    def check_sheet(self, case, sheet, control):
        before = 0
        m = network_clearance.measure(sheet, control)
        for field in ("water_hits", "water_backings", "water_leaders",
                      "road_hits", "road_backings", "stream_hits", "stream_backings"):
            self.assertEqual(m[field], 0, (sheet["page"], field))
        rows = network_clearance.associations(sheet, control)
        for name, row in rows.items():
            key = (*case, sheet["page"], name)
            before += self.check_name(key, row)
        self.assertEqual(len(rows), m["labels"])
        self.assertAlmostEqual(sum(r["leader_pt"] for r in rows.values()), m["leader_total_pt"])
        if case == JUNIPER:
            self.assertEqual(m["labels"], 11)
            # Measure both leaders separately, including the parts under dots.
            # An aggregate improvement could conceal one longer leader.
            for name, old in (("Rim Spur", 82.71), ("Dry Gulch", 45.04)):
                self.assertLess(rows[name]["leader_pt"], old - TOLERANCE_PT, name)
            self.assertLess(m["leader_total_pt"], 331.13 - TOLERANCE_PT)
        return m, before, rows


class NetworkMatrix(NetworkComparison, TestCase):
    def test_first_attempts_across_network_layouts(self):
        sources = ("copper-vale", "juniper-wash", "alder-fork", "basalt-brook")
        seen = set()
        pages = roads = streams = leaders = 0
        length = longest = 0.
        for case in product(sources, ("series", "overview"), (11, 14)):
            with self.subTest(case=case), TemporaryDirectory() as root:
                spec, art, source = render(Path(root), *case)
                versions = atlas.read(art, "run.json")["versions"]
                self.assertEqual((versions["road_clearance"], versions["placement"]), ("5", "preferred"))
                for note in versions.get("stream_clearance_fallback", "").split(","):
                    self.assertTrue(not note or note.endswith(":preferred:limited:best"), note)
                for check in atlas.inspect_atlas(spec, art, source)["checks"]:
                    if check["id"] not in {"VIS-01", "RUN-01"}:
                        self.assertEqual(check["verdict"], "pass", check)
                controls = atlas.controls(spec, art, source)
                sheets = atlas.layout(spec, art, len(controls))
                before = after = 0
                for sheet, control in zip(sheets, controls, strict=True):
                    m, prior, rows = self.check_sheet(case, sheet, control)
                    seen.update((*case, sheet["page"], name) for name in rows)
                    before += prior
                    roads += m["road_crossings"]
                    streams += m["stream_crossings"]
                    leaders += m["leaders"]
                    length += m["leader_total_pt"]
                    longest = max(longest, m["leader_max_pt"])
                    after += m["road_crossings"] + m["stream_crossings"]
                pages += len(sheets)
                print(*case, f"pt, {len(sheets)} sheets, {before} → {after} contacts", flush=True)
        self.assertEqual((pages, len(seen)), (28, 146))
        self.assertTrue(V4.keys() <= seen, V4.keys()-seen)
        self.assertEqual(sum(roads+streams for roads, streams, _ in V3.values()), 21)
        self.assertEqual(sum(roads+streams for roads, streams, _ in V4.values()), 16)
        # Hold the measured v4 gains over v3 (3 road and 18 stream contacts,
        # 40 leaders totalling 1777.58 pt, longest 86.02 pt).
        self.assertLessEqual(roads, 2)
        self.assertLessEqual(streams, 14)
        self.assertLessEqual(leaders, 38)
        self.assertLessEqual(length, 1640.55 + TOLERANCE_PT)
        self.assertLessEqual(longest, 82.71 + TOLERANCE_PT)
        print(f"16 first attempts, {pages} sheets, {len(seen)} names, 16 → {roads+streams} contacts, "
              f"{leaders} leaders totalling {length:.2f} pt, longest {longest:.2f} pt")
