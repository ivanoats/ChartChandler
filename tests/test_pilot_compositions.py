"""Check schedule invariants without private tasks, and the versioned factory binding."""
from collections import Counter
from itertools import combinations
from unittest import TestCase, skipUnless

from chart_chandler import pilot, pilot_preview
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.pilot_schedule import COMPOSITIONS, EDITIONS, SLOTS, job_key, styled_schedule


class LayoutTests(TestCase):
    def test_orthogonal_assignment(self):
        tasks = [dict(id=str(i), family=str(i//3), correct=i%4,
                      requirements=dict(imprint="neutral", geography=dict(source=str(i)))) for i in range(12)]
        for seed in (*range(64), 13001, 2**32-1):
            rows = styled_schedule(tasks, seed, composed=True)
            self.assertEqual(rows, styled_schedule(tasks[::-1], seed, composed=True))
            self.assertEqual(len(set(map(job_key, rows))), 48)
            self.assertEqual(len({r["code"] for r in rows}), 48)
            pairs = Counter()
            for axis, keys in (("slot", SLOTS), ("edition", EDITIONS), ("composition", COMPOSITIONS)):
                for key in keys:
                    group = [r for r in rows if r[axis] == key]
                    points = [r["order"].index(tasks[int(r["brief"])]["correct"]) for r in group]
                    self.assertCountEqual(points, list(range(4)) * (6 if axis == "composition" else 3))
                    if axis == "slot":
                        order = [r["composition"] for r in group]
                        for start in range(0, 12, 4):
                            self.assertCountEqual(order[start:start+4], COMPOSITIONS * 2)
                        for start in range(10):
                            self.assertEqual(len(set(order[start:start+3])), 2)
                        for layout in COMPOSITIONS:
                            self.assertCountEqual(set(r["edition"] for r in group if r["composition"] == layout),
                                                  EDITIONS)
            for task in tasks:
                group = [r for r in rows if r["brief"] == task["id"]]
                self.assertCountEqual([r["order"].index(task["correct"]) for r in group], range(4))
                self.assertCountEqual([r["composition"] for r in group], COMPOSITIONS * 2)
                for layout in COMPOSITIONS:
                    pairs[tuple(sorted(r["edition"] for r in group if r["composition"] == layout))] += 1
            self.assertEqual(pairs, dict.fromkeys(combinations(sorted(EDITIONS), 2), 4))

    def test_layout_needs_neutral_edition_and_is_bound_to_approval(self):
        req = dict(purpose="Trace the trail", audience="Visitors", needs=["paper"], page_budget=2,
                   geography={"source": "reed-fen"}, composition="folio")
        for extra in ({}, dict(edition="field"), dict(imprint="neutral"),
                      dict(imprint="neutral", edition="field", composition="unknown"),
                      dict(imprint="neutral", edition="field", medium="both")):
            self.assertEqual(propose(dict(req, **extra))["status"], "needs_input")
        specs = [drafts(propose(dict(req, composition=c, edition="field", imprint="neutral")))[0]
                 for c in COMPOSITIONS]
        self.assertNotEqual(digest(specs[0]), digest(specs[1]))
        specs[0]["restrictions"][-1] = specs[1]["restrictions"][-1]
        with self.assertRaises(ValueError):
            resolve(specs[0])
        for label in COMPOSITIONS:
            self.assertTrue(pilot_preview.has_producer_cue(label.title() + " proof"))

    @skipUnless(all((ROOT / f"fixtures/oracles/s13-{name}.json").is_file() for name in ("practice", "masked")),
                "Private guided pilot rosters")
    def test_every_approved_map_matches_its_assignment(self):
        protocol, specs, _, rows = pilot._freeze(13001, version_id=4)
        self.assertEqual(protocol["version"], "s13-plan-4")
        self.assertEqual(len(specs), 52)
        practice = pilot._examples(protocol)
        self.assertEqual(len(practice), 16)
        self.assertEqual(Counter(b["composition"] for b in protocol["briefs"]), dict.fromkeys(COMPOSITIONS, 26))
        for row in rows + practice:
            spec = specs[job_key(row)[0]]
            self.assertEqual(resolve(spec)["answers"]["composition"], row["composition"])
