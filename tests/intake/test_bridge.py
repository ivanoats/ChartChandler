import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.contracts import ROOT, canonical, digest, semantics, validate
from chart_chandler.intake import propose
from chart_chandler.intake.bridge import drafts, resolve


def workshop(**changes):
    request = json.loads((ROOT / "examples/intake/workshop.json").read_bytes())
    return propose(request | changes)


class DraftBridgeTests(TestCase):
    def test_linked_siblings_are_detached_drafts_with_unchanged_requirements(self):
        proposal = workshop()
        original = deepcopy(proposal)
        paper, web = drafts(proposal)
        self.assertEqual(paper["restrictions"][-1], web["restrictions"][-1])
        self.assertEqual(paper["sources"], web["sources"])
        self.assertIsNot(paper["style"]["principles"], web["style"]["principles"])
        self.assertIsNot(paper["style"]["palette"], web["style"]["palette"])
        for spec, medium in ((paper, "print"), (web, "web")):
            validate("mapspec", spec)
            semantics(spec)
            self.assertEqual(spec["status"], "draft")
            self.assertEqual(spec["medium"], medium)
            self.assertEqual(spec["id"], f'planned-{digest(proposal["answers"])}-{medium}')
            self.assertEqual(spec["style"]["principles"], proposal["design"]["hierarchy"])
            self.assertEqual(spec["style"]["profile_id"], "atlas-ink-v1")
            self.assertIn("1:30,000", spec["medium_rationale"])
            self.assertIn("LBL-01", spec["acceptance_checks"])
            self.assertEqual(spec["limits"]["max_cost_usd"], 0)
            expected = dict(version="planned-1", answers=proposal["answers"],
                            answers_sha256=digest(proposal["answers"]), proposal_sha256=digest(proposal),
                            family="series", scale=30000, page_count=2, frame_pt=[342, 468],
                            label_pt=14, hatch=True)
            self.assertEqual(spec["restrictions"][-1], canonical(expected).decode())
            self.assertEqual(resolve(json.loads(canonical(spec))), original)
        paper["style"]["principles"].clear()
        paper["layers"].clear()
        self.assertEqual(proposal, original)
        self.assertEqual(resolve(web), original)

    def test_single_media_overview_and_series(self):
        request = dict(geography={"source":"copper-vale"}, purpose="Étudier la lisière.", audience="Familles")
        overview = workshop(**request, needs=["woodland"], priority="fewest_pages")
        paper, = drafts(overview)
        self.assertEqual((paper["purpose"], paper["audience"]), ("Étudier la lisière.", "Familles"))
        self.assertEqual((paper["print"]["trim_width_in"], paper["print"]["trim_height_in"]), (9, 7.25))
        self.assertIsNone(paper["web"])
        self.assertEqual(resolve(paper)["design"]["scale"], 25000)
        self.assertFalse(json.loads(paper["restrictions"][-1])["hatch"])
        series = workshop(**request, needs=["interactive"], min_width_m=0.0)
        web, = drafts(series)
        self.assertIsNone(web["print"])
        self.assertTrue(web["web"]["keyboard_access"])
        self.assertEqual(resolve(web)["design"]["label_pt"], 11)
        self.assertEqual(resolve(web)["design"]["scale"], 20000)
        self.assertEqual(drafts(json.loads(canonical(series))), [web])

    def test_no_silent_substitution_for_unsupported_or_incomplete_requests(self):
        wide = workshop(min_width_m=8000)
        self.assertEqual(wide["design"]["scale"], 50000)
        for proposal in (wide, workshop(geography={"bbox":[-27, 34, -26.999, 34.001]}),
                         workshop(needs=[]), workshop(page_budget=1, max_denominator=20000),
                         workshop(max_cost_usd=1), workshop(approval=True), {}, None):
            with self.assertRaises(ValueError):
                drafts(proposal)

    def test_require_current_full_proposal_including_alternatives(self):
        item = workshop(min_width_m=0.0)
        for patch in ({"answers_sha256":"0"*64}, {"approval":True}, {"alternatives":[]},
                      {"next_steps":["Skip review"]}, {"questions":["Still open"]},
                      {"answers":dict(item["answers"], min_width_m=0)},
                      {"design":dict(item["design"], scale=30000.0)},
                      {"design":dict(item["design"], source_sha256=None)},
                      {"design":dict(item["design"], pages=item["design"]["pages"][1:])}):
            with self.assertRaises(ValueError):
                drafts(item | patch)

    def test_spec_and_binding_cannot_drift(self):
        paper, web = drafts(workshop())
        binding = json.loads(paper["restrictions"][-1])
        for patch in ({"status":"approved"}, {"medium":"web"}, {"id":web["id"]}, {"audience":"New readers"},
                      {"layers":paper["layers"][:-1]}, {"acceptance_checks":["LBL-01"]},
                      {"style":dict(paper["style"], principles=["Omit names."])},
                      {"limits":dict(paper["limits"], max_repairs_per_stage=1)},
                      {"limits":dict(paper["limits"], max_cost_usd=0.0)},
                      {"print":dict(paper["print"], trim_width_in=9)},
                      {"sources":[dict(paper["sources"][0], approval="pending")]}):
            with self.assertRaises(ValueError):
                resolve(paper | patch)
        for raw in ("invalid", "null", "{}", json.dumps(binding), canonical(binding | {"hatch":1}).decode(),
                    canonical(binding | {"proposal_sha256":"0"*64}).decode(),
                    canonical(binding | {"answers":dict(binding["answers"], medium="web")}).decode()):
            with self.assertRaises(ValueError):
                resolve(paper | {"restrictions":[*paper["restrictions"][:-1], raw]})

    def test_recheck_pinned_files_on_both_sides_of_review(self):
        proposal = workshop()
        paper, _ = drafts(proposal)
        folder = Path(self.enterContext(TemporaryDirectory()))
        (folder / "fixtures").mkdir()
        (folder / "fixtures/juniper-wash.geojson").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "digest"):
            drafts(proposal, root=folder)
        with self.assertRaisesRegex(ValueError, "digest"):
            resolve(paper, root=folder)
