"""A6. No production code supplies the expected treatment or frame controls."""
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chart_chandler import pdf_fixtures as pdf
from shapely.geometry import LineString

from chart_chandler.contracts import ROOT, canonical, digest, save
from chart_chandler.evaluate import atlas, planned
from chart_chandler.evaluate.pending import pending_report
from chart_chandler.evaluate.registry import _palette
from tests.acceptance.test_brief_checks import overview, STAMP


def fixture():
    spec, candidate, original = overview()
    answers = dict(audience="Birder", purpose="Compare canopy at stops",
                   geography={"source": "copper-vale"}, needs=["monochrome", "woodland", "large_type"],
                   page_budget=1)
    binding = dict(version="planned-1", answers=answers, answers_sha256=digest(answers),
                   proposal_sha256="b"*64, family="overview", page_count=1,
                   frame_pt=[540, 342], scale=25000, label_pt=14, hatch=True)
    spec.update(id=f"planned-{digest(answers)}-print", purpose=answers["purpose"], audience=answers["audience"])
    spec["style"].update(profile_id="atlas-ink-v1", palette=_palette("atlas-ink-v1"))
    spec["print"]["formats"] = ["PDF", "PNG"]
    spec["restrictions"].append(canonical(binding).decode())
    candidate.update(approved_spec_hash=digest(spec))
    return spec, candidate, original


class PlannedControls(unittest.TestCase):
    def test_dedicated_binding_preserves_reviewed_terms_and_rejects_ambiguity(self):
        from chart_chandler.intake import propose
        from chart_chandler.intake.bridge import drafts

        proposal = propose(json.loads((ROOT / "examples/intake/workshop.json").read_bytes()))
        old = drafts(proposal, version="0.1")
        revised = drafts(proposal, version="0.2")
        for legacy, current in zip(old, revised, strict=True):
            with self.subTest(medium=current["medium"]):
                request = planned.binding(current)
                self.assertEqual(request["proposal_sha256"], digest(proposal))
                self.assertEqual(request, planned.binding(legacy))
                self.assertEqual(current, legacy | dict(version="0.2", reviewed_proposal=request,
                                                        restrictions=legacy["restrictions"][:-1]))
                self.assertNotEqual(digest(current), digest(legacy))
                for forged in (
                    legacy | dict(reviewed_proposal=request),
                    current | dict(version="0.1"),
                    current | dict(restrictions=legacy["restrictions"]),
                    current | dict(restrictions=current["restrictions"][:-1]),
                    current | dict(reviewed_proposal=None),
                    current | dict(reviewed_proposal=request | dict(label_pt=11)),
                    current | dict(reviewed_proposal=request | dict(answers_sha256="a"*64)),
                ):
                    with self.assertRaises(ValueError):
                        planned.binding(forged)

    def test_request_constraints_survive_even_if_the_candidate_is_rehashed(self):
        spec, candidate, original = fixture()
        result = pending_report(spec, candidate, original, created_at=STAMP)
        self.assertIn("fail", [c["verdict"] for c in result["checks"] if c["id"] == "LBL-01"])
        for updates in (dict(scale=50000), dict(page_count=2), dict(label_pt=11),
                        dict(hatch=False), dict(frame_pt=[342, 468]), dict(answers_sha256="2"*64)):
            changed = deepcopy(spec)
            changed["restrictions"][-1] = canonical(planned.binding(spec) | updates).decode()
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                pending_report(changed, candidate | dict(approved_spec_hash=digest(changed)), original, created_at=STAMP)
        for updates in (dict(medium="web"), dict(audience="Other"), dict(purpose="Other")):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                planned.binding(spec | updates)
        spec["style"]["palette"]["woodland"] = "#FFFFFF"
        with self.assertRaisesRegex(ValueError, "treatment"):
            planned.binding(spec)

    def test_dense_mobile_hatching_corrects_only_verified_viewport_rounding(self):
        from shapely.geometry import box

        spec, _, _ = fixture()
        control = dict(request=planned.binding(spec), frame=(0, 0, 342, 468), phase=0,
                       objects={"wood": ("woodland", box(0, 0, 342, 342))})
        # Independent analytic cuts through a square. Height rounds down on mobile.
        scale = .999982
        pad = 171 * (1 - scale)
        cuts = []
        for v in range(8, 684, 8):
            start, end = max(0, v - 342), min(342, v)
            cuts.append([(pad + start * scale, end * scale), (pad + end * scale, start * scale)])
        sheet = dict(buttons=[], labels=[], hatched_key=True, frame=(0, 0, 342, 468*scale),
                     viewportLinear=(scale, 0, 0, scale), hatches=cuts,
                     hatchInk=[("rgb(85, 85, 85)", .35)] * len(cuts))
        colors = spec["style"]["palette"]
        planned.treatment(sheet, control, colors)
        # An extra fraction of a pixel in height leaves the width limiting.
        taller = [[((x - pad) / scale, y / scale + .005) for x, y in line] for line in cuts]
        planned.treatment(sheet | dict(frame=(0, 0, 342, 468.01), viewportLinear=(1, 0, 0, 1),
                                       hatches=taller), control, colors)
        for patch in (
            dict(viewportLinear=(1, 0, 0, 1)),
            dict(viewportLinear=(1, 0, 0, scale)),  # preserveAspectRatio="none"
            dict(hatches=[[(x + .04, y) for x, y in line] for line in cuts]),  # Same length, displaced.
            dict(frame=(0, 0, 342, 467)),
            dict(hatches=cuts[1:]),
            dict(hatches=[cuts[1], *cuts[1:]]),
            # Each shortened end is within the pointwise tolerance. The aggregate is not.
            dict(hatches=[(a, (x - .008, y + .008)) for a, (x, y) in cuts]),
        ):
            with self.subTest(fields=list(patch)), self.assertRaisesRegex(ValueError, "woodland"):
                planned.treatment(sheet | patch, control, colors)

    def test_rank_is_independent_of_claimed_fit(self):
        route = LineString([(0, 0), (5500, 100)])
        request = dict(answers=dict(page_budget=2), family="series", page_count=2, scale=30000)
        self.assertEqual(planned.expected_layout(request, route), ("series", 30000, 2))
        for limits in ({"min_width_m": 3620}, {"max_denominator": 25000}, {"page_budget": 1},
                       {"priority": "fewest_pages"}, {"layout": "overview"}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                planned.expected_layout(request | dict(answers=request["answers"] | limits), route)
        with self.assertRaises(ValueError):
            planned.expected_layout(request | dict(scale=40000), route)

    def test_wrong_type_size_in_the_pdf_is_not_a_placement_problem(self):
        spec, _, _ = fixture()
        folder = Path(self.enterContext(TemporaryDirectory()))
        with pdf.open() as book:
            for size in (14, 11):
                page = book.new_page(width=666, height=540)
                page.insert_text((80, 120), "Mill Gate", fontsize=size, color=(21/255,)*3)
                page.draw_line((63, 100), (71, 92), color=(85/255,)*3, width=.35)
                page.draw_line((335, 475), (338, 472), color=(85/255,)*3, width=.35)
            book.save(folder/"atlas.pdf")
        good, small = atlas.print_sheets(folder, spec, 2)
        from shapely.geometry import box
        control = dict(request=planned.binding(spec), frame=(0, 0, 540, 342),
                       phase=0, objects={"grove": ("woodland", box(0, 0, 8, 8))})
        palette = spec["style"]["palette"]
        planned.treatment(good, control, palette)
        with self.assertRaisesRegex(ValueError, "size"):
            planned.treatment(small, control, palette)
        for patch in [dict(hatches=[]), dict(hatched_key=False), dict(hatches=[[(0, 7), (8, -1)]])]:
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "woodland|Woodland"):
                planned.treatment(good | patch, control, palette)

    @unittest.skipUnless(os.getenv("CHART_BROWSER_TESTS") or os.getenv("CHART_CHANDLER_NATIVE"),
                         "Set CHART_BROWSER_TESTS=1 with Chromium installed")
    def test_rehashed_web_edits_cannot_trigger_a_placement_repair(self):
        # The workflow supplies a black-box specimen only. Alter delivered CSS
        # without changing the approved request or any upstream checkpoint.
        from chart_chandler.intake import propose
        from chart_chandler.intake.bridge import drafts
        from chart_chandler.workflow import stages

        folder = Path(self.enterContext(TemporaryDirectory()))
        _, spec = drafts(propose(json.loads((ROOT/"examples/intake/workshop.json").read_bytes())))
        callbacks = stages({"hash": "1"*64})
        paths = {}
        for name in ("source", "design", "render"):
            out = folder/name
            out.mkdir()
            callbacks[name](spec, paths, out)
            paths[name] = out
        art = paths["render"]
        template = (art/"index.html").read_text()
        run = atlas.read(art, "run.json")
        for css in ("", ".stop-label{font-size:11px!important}", ".woodland-hatch{opacity:0!important}"):
            with self.subTest(css=css):
                path = art/"index.html"
                changed = template.replace("</style>", css + "</style>")
                self.assertEqual(changed != template, bool(css))
                path.write_text(changed)
                run["sha256"][path.name] = atlas.digest(path)
                save(art/"run.json", run)
                report = atlas.inspect_atlas(spec, art, paths["source"])
                checks = {c["id"]:c["verdict"] for c in report["checks"]}
                self.assertEqual(checks["DEL-01"], "pass")
                self.assertEqual(checks["WEB-01"], "pass")
                self.assertEqual(checks["GEO-02"], "fail" if css else "pass", report)
                if css:
                    self.assertEqual(checks["LBL-01"], "unverified")
                self.assertFalse(report["accepted"])
        edited = atlas.read(art, "atlas.json")
        edited["proposal"]["answers"]["page_budget"] = 6
        save(art/"atlas.json", edited)
        with self.assertRaisesRegex(ValueError, "proposal"):
            atlas.controls(spec, art, paths["source"])
