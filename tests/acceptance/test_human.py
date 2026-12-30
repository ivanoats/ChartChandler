"""A6 synthetic records only. No persisted decisions or actual owner sign-off."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chart_chandler.contracts import canonical, digest, save
from chart_chandler.evaluate.human import adjudicate, eligible
from chart_chandler.evaluate.pending import pending_report
from chart_chandler.evaluate.planned import binding
from chart_chandler.evaluate.s9 import check_review
from tests.acceptance.test_planned_atlas import fixture, STAMP


def form(job, repeat=None, decision="approve"):
    return dict(version="human-review-1", binding=deepcopy(job["binding"]),
                repeat=deepcopy(repeat["binding"]) if repeat else None,
                decision=decision, reason="Stops read in route order.",
                dimensions=dict(geographic_integrity="The bends match the control route.",
                                cartographic_craft="Labels clear the stream.",
                                aesthetic_quality="The muted grove pattern recedes.",
                                communication_effectiveness="The birding stops stand out."),
                revision="Move the south label above the path." if decision == "repair" else "")


def record(job, repeat, submission, reviewer="Fixture owner", stamp=STAMP):
    return adjudicate(job, repeat, submission, reviewer=reviewer, stamp=stamp)


class HumanReview(unittest.TestCase):
    def job(self, name="b", *, recovered=False, failed=None, web=False, product=None,
            design="d", source="e", tool="1", font="1", seed=2, missing=None, scope=None):
        spec, candidate, original = fixture()
        if web:
            request = binding(spec)
            request["answers"]["medium"] = "web"
            request["answers_sha256"] = digest(request["answers"])
            spec.update(id=f"planned-{request['answers_sha256']}-web", medium="web", print=None,
                        web=dict(keyboard_access=True, interaction=["pan", "zoom", "legend", "feature_details"]))
            spec["restrictions"][-1] = canonical(request).decode()
            checks = original["checks"]
            checks[:] = [c for c in checks if not c["id"].startswith("PRT-")]
            checks.append(checks[0] | dict(id="WEB-01"))
            spec["acceptance_checks"] = [c["id"] for c in checks]
            candidate.update(medium="web", adapter="svg")
        spec.update(status="draft", **(scope or {}))
        for row in original["checks"]:
            if row["id"] == "LBL-01":
                row["verdict"] = "pass"
            if row["id"] == failed:
                row["verdict"] = "fail"
        approval = dict(id=name*32, version="0.1", draft_id="0"*32, spec_sha256=digest(spec),
                        source_sha256=source*64, max_cost_usd=0, reviewer="Test only", approved_at=STAMP)
        folder = Path(self.enterContext(TemporaryDirectory()))
        paths = ["data.geojson", "atlas.json"] + (["index.html"] if web else ["atlas.pdf", "page-01.png"])
        products = {path: digest(path) for path in paths if path != missing}
        if product:
            products[product] = digest("replacement")
        save(folder/"run.json", dict(version="0.1", spec_sha256=digest(spec), approval_sha256=digest(approval),
                                     source_sha256=approval["source_sha256"], design_sha256=design*64,
                                     versions=dict(test=tool), sha256=products))
        files = products | {"run.json": sha256((folder/"run.json").read_bytes()).hexdigest()}
        candidate.update(id="candidate-"+name, run_id=name, attempt_id="render-"+name,
                         approved_spec_hash=digest(spec), render_seed=seed, tools=[dict(id="test", revision=tool)],
                         fonts=[dict(id="test", revision=font)],
                         artifacts=[dict(path=k, sha256=v) for k, v in files.items()])
        qa = pending_report(spec, candidate, original, created_at=STAMP)
        pins = dict(job_id=name, medium=spec["medium"], spec_sha256=digest(spec), approval_sha256=digest(approval),
                    attempt_id=candidate["attempt_id"], candidate_sha256=digest(candidate),
                    qa_sha256=digest(qa), artifacts=files)
        return dict(binding=pins, candidate=candidate, approval=approval, qa=qa, spec=spec, original=original,
                    inputs=dict(render=folder), recovery=recovered)

    def setUp(self):
        self.job_a = self.job("a", recovered=True)
        self.job_b = self.job()

    def test_approval_supplements_only_visual_and_repeat_checks_without_mutation(self):
        for web in (False, True):
            a, b = self.job("a", web=web), self.job(web=web, recovered=True)
            submission = form(a, b)
            before = deepcopy((a, b, submission))
            self.assertTrue(eligible(a, b))
            result = record(a, b, submission)
            self.assertEqual(result, record(a, b, submission))
            self.assertEqual(before, (a, b, submission))
            review, qa = result["review"], result["qa"]
            self.assertEqual((review["reviewer_role"], review["scope"]), ("owner", "benchmark"))
            check_review(a["spec"], a["candidate"], qa, review,
                         trusted_qa_hash=digest(qa), trusted_review_hash=digest(review))
            for old, new in zip(a["qa"]["checks"], qa["checks"], strict=True):
                self.assertEqual(new["verdict"], "pass")
                if old["id"] == "VIS-01":
                    self.assertIn(digest(submission), new["observed"])
                    self.assertIn(digest(a["qa"]), new["observed"])
                    self.assertEqual(new["evidence_ref"], "index.html" if web else "atlas.pdf")
                elif old["id"] == "RUN-01":
                    self.assertIn(digest(b["binding"]), new["observed"])
                    self.assertIn(digest(b["qa"]), new["observed"])
                else:
                    self.assertEqual(new, old)
            changed = deepcopy(submission)
            changed["dimensions"]["cartographic_craft"] = "No collisions near the grove."
            self.assertNotEqual(review["id"], record(a, b, changed)["review"]["id"])
            self.assertNotEqual(review["id"], record(a, b, submission, reviewer="Other owner")["review"]["id"])

    def test_dissent_cannot_clear_a_failure_or_modify_pending_evidence(self):
        a = self.job("a", failed="LBL-01", recovered=True)
        self.assertFalse(eligible(a, None))
        for decision in ("repair", "reject"):
            for repeat in (None, self.job_b):
                submission = form(a, repeat, decision)
                result = record(a, repeat, submission)
                self.assertEqual(result["qa"], a["qa"])
                self.assertEqual(result["review"]["decision"], decision)
                self.assertEqual(result["review"]["qa_hash"], digest(a["qa"]))
                if decision == "repair":
                    self.assertIn(submission["revision"], result["review"]["reasons"])
        self.denied(a, self.job_b)

    def denied(self, a, b):
        self.assertFalse(eligible(a, b))
        with self.assertRaises(ValueError):
            record(a, b, form(a, b))

    def test_no_approval_without_distinct_clean_and_recovered_identical_runs(self):
        a, b = self.job_a, self.job_b
        self.denied(a, None)
        self.denied(a, a | dict(recovery=False))
        self.denied(a | dict(recovery=False), b)
        self.denied(a, b | dict(recovery=True))
        self.denied(a | dict(recovery=1), b)
        self.denied(self.job("a", recovered=True, missing="atlas.pdf"), self.job(missing="atlas.pdf"))
        for delta in (dict(product="atlas.pdf"), dict(product="atlas.json"), dict(product="data.geojson"),
                      dict(product="page-01.png"), dict(product="extra.json"), dict(font="2"), dict(tool="2"),
                      dict(source="a"), dict(seed=3), dict(design="c"), dict(failed="LBL-01"),
                      dict(failed="VIS-01"), dict(failed="RUN-01"), dict(scope=dict(title="Other"))):
            with self.subTest(delta=delta):
                self.denied(a, self.job(**delta))

    def test_stale_bindings_cannot_be_replayed_even_for_negative_decisions(self):
        a, b = self.job_a, self.job_b
        for key in ("binding", "repeat"):
            for name in a["binding"]:
                submission = form(a, b, "repair")
                submission[key][name] = {}
                with self.subTest(key=key, name=name), self.assertRaises(ValueError):
                    record(a, b, submission)
        for key in ("qa", "original"):
            forged = deepcopy(a)
            forged[key]["checks"][0]["expected"] = "modified"
            forged["binding"]["qa_sha256"] = digest(forged["qa"])
            self.denied(forged, b)
        (b["inputs"]["render"]/"run.json").write_bytes(b"{}")
        self.denied(a, b)

    def test_require_owner_observations_decision_time_and_specific_repair(self):
        a, b = self.job_a, self.job_b
        data = form(a, b)
        for patch in (dict(dimensions={}), dict(dimensions=data["dimensions"] | dict(aesthetic_quality="  TBD ")),
                      dict(reason=""), dict(reason="x"*1025), dict(reason=1), dict(decision="repair"),
                      dict(decision="repair", revision="--"), dict(decision="reject", revision="revise"),
                      dict(decision="approve", revision="revise"), dict(version="v2"), dict(scope="release"),
                      dict(decision="maybe"), dict(reviewer="untrusted")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                record(a, b, data | patch)
        for args in (dict(reviewer=" "), dict(reviewer="TEST DOUBLE"), dict(stamp="2026-01-01T00:00:00Z"),
                     dict(stamp="9999-01-01T00:00:00Z"), dict(stamp="2026-01-01T00:00:02+00:00")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                record(a, b, data, **args)
