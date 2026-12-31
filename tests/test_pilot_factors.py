"""Public S13 checks with dummy questions and synthetic print requirements."""
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
from unittest import TestCase, skipUnless

from chart_chandler import pilot, pilot_preview
from chart_chandler.atlas_records import adapter, spec_fonts
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve
from chart_chandler.pilot_schedule import (COMPOSITIONS, EDITIONS, SLOTS, STAGES, TREATMENTS, assign_treatments, job_key,
                                           practice_schedule, styled_schedule)


class PipelineTests(TestCase):
    def test_all_combinations_are_balanced_across_seeds(self):
        tasks = [dict(id=str(i), family=str(i//3), correct=i%4,
                      requirements=dict(imprint="neutral", geography=dict(source=str(i)))) for i in range(12)]
        axes = {"composition": COMPOSITIONS, **TREATMENTS}
        for seed in (*range(64), 13001, 2**32-1):
            rows = styled_schedule(tasks, seed, composed=True)
            previous = {r["code"] for r in rows}
            assign_treatments(rows, seed)
            reverse = styled_schedule(tasks[::-1], seed, composed=True)
            assign_treatments(reverse, seed)
            self.assertEqual(reverse, rows)
            self.assertEqual(Counter(tuple(r[k] for k in axes) for r in rows),
                             dict.fromkeys(product(*axes.values()), 3))
            practice = practice_schedule(["t01", "t02", "t03", "t04"], seed, composed=True)
            assign_treatments(practice, seed, practice=True)
            self.assertEqual(len({r["code"] for r in rows + practice} | previous), 112)
            for slot in SLOTS:
                group = [r for r in rows if r["slot"] == slot]
                examples = [r for r in practice if r["slot"] == slot]
                for i in range(0, 12, 4):
                    self.assertCountEqual([r["pipeline"] for r in group[i:i+4]], ["press", "reportlab"]*2)
                for a, b in combinations(TREATMENTS, 2):
                    self.assertEqual(len({(r[a], r[b]) for r in examples}), 4)
            for k, variants in axes.items():
                for axis, values, size in (("brief", [t["id"] for t in tasks], 2), ("slot", SLOTS, 6),
                                           ("edition", EDITIONS, 6)):
                    for v in values:
                        self.assertEqual(Counter(r[k] for r in rows if r[axis] == v), dict.fromkeys(variants, size))
                for v in variants:
                    self.assertEqual(Counter(r["order"].index(int(r["brief"]) % 4) for r in rows if r[k] == v),
                                     dict.fromkeys(range(4), 6))

    def test_stage_crossing_without_rosters(self):
        tasks = [dict(id=str(i), family=str(i//3), correct=i%4,
                      requirements=dict(imprint="neutral", geography=dict(source=str(i)))) for i in range(12)]
        axes = {"composition": COMPOSITIONS, **TREATMENTS, **STAGES}
        for seed in (*range(64), 13001, 2**32-1):
            rows = styled_schedule(tasks, seed, composed=True)
            previous = deepcopy(rows)
            assign_treatments(previous, seed)
            assign_treatments(rows, seed, staged=True)
            for old, new in zip(previous, rows, strict=True):
                self.assertNotEqual(old["code"], new["code"])
                for field in old.keys() - {"code"}:
                    self.assertEqual(new[field], old[field])
            for a, b in combinations(axes, 2):
                self.assertEqual(Counter((r[a], r[b]) for r in rows),
                                 dict.fromkeys(product(axes[a], axes[b]), 12))
            self.assertEqual(Counter(tuple(r[k] for k in STAGES) for r in rows),
                             dict.fromkeys(product(*STAGES.values()), 6))
            practice = practice_schedule(["t01", "t02", "t03", "t04"], seed, composed=True)
            assign_treatments(practice, seed, practice=True, staged=True)
            self.assertEqual(len({r["code"] for r in rows + practice + previous}), 112)
            for slot in SLOTS:
                warmup = [r for r in practice if r["slot"] == slot]
                for a, b in combinations(STAGES, 2):
                    self.assertEqual(len({(r[a], r[b]) for r in warmup}), 4)
            for k, options in STAGES.items():
                for column, values, count in (("slot", SLOTS, 6), ("edition", EDITIONS, 6),
                                              ("brief", [t["id"] for t in tasks], 2)):
                    self.assertEqual(Counter((r[column], r[k]) for r in rows),
                                     dict.fromkeys(product(values, options), count))
                self.assertEqual(Counter((r["order"].index(int(r["brief"]) % 4), r[k]) for r in rows),
                                 dict.fromkeys(product(range(4), options), 6))
        for name in ("Poppler", "pdftoppm", "Compositor", "survey preparation", "atlas preparation"):
            self.assertTrue(pilot_preview.has_producer_cue(name))

    @skipUnless(all((ROOT / f"fixtures/oracles/s13-{name}.json").is_file() for name in ("practice", "masked")),
                "Private guided pilot rosters")
    def test_version_five_freezes_main_and_teaching_artwork(self):
        plan, specs, _, rows = pilot._freeze(13001, version_id=5)
        self.assertEqual(plan["version"], "s13-plan-5")
        examples = pilot._examples(plan)
        self.assertEqual((len(rows), len(examples), len(specs)), (48, 16, 52))
        jobs = {b["id"]: b for b in plan["briefs"]}
        self.assertEqual(set(jobs), set(specs))
        for row in rows + examples:
            key = job_key(row)[0]
            spec = specs[key]
            self.assertEqual(jobs[key]["spec_sha256"], digest(spec))
            answers = resolve(spec)["answers"]
            self.assertEqual(adapter(spec), row["pipeline"])
            for field in ("edition", "composition", *TREATMENTS):
                self.assertEqual(row[field], jobs[key][field])
                self.assertEqual(row[field], answers[field])

    def test_only_complete_reviewed_treatments(self):
        req = dict(purpose="Trace the path", audience="Walkers", needs=["paper"], page_budget=1,
                   geography={"source": "reed-fen"}, composition="folio", edition="field", imprint="neutral",
                   pipeline="press", inks="alternative", symbols="diamond")
        for name in ("composition", "edition", "imprint", *TREATMENTS):
            for invalid in ({k: v for k, v in req.items() if k != name}, {**req, name: "unknown"}):
                self.assertEqual(propose(invalid)["status"], "needs_input")
        proposals = [propose(dict(req, **options)) for options in
                     (dict(zip(TREATMENTS, levels, strict=True)) for levels in product(*TREATMENTS.values()))]
        specs = [drafts(p)[0] for p in proposals]
        self.assertEqual(len(set(map(digest, specs))), 8)
        self.assertEqual(len({p["design"]["profile_sha256"] for p in proposals}), 8)
        self.assertEqual(len({digest(s["style"]["palette"]) for s in specs}), 2)
        for p, spec in zip(proposals, specs, strict=True):
            self.assertEqual(resolve(spec), p)
            self.assertEqual(adapter(spec), p["answers"]["pipeline"])
            self.assertEqual(spec["style"]["palette"], p["design"]["palette"])
            if adapter(spec) == "press":
                self.assertTrue(all("viewer supplied" in f["revision"] for f in spec_fonts(spec)))
            changed = deepcopy(spec)
            changed["style"]["palette"]["route"] = "#123456"
            with self.assertRaises(ValueError):
                resolve(changed)
        for cue in ("Press pipeline", "Press", "pypdf", "PDFium", "ReportLab", "diamond symbols",
                    "round stops", "standard-palette", "alternative inks"):
            self.assertTrue(pilot_preview.has_producer_cue(cue))
