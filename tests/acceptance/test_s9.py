"""S9 adversarial contract tests. These are local test doubles, never decisions."""
from copy import deepcopy
import json
from unittest import TestCase

from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate.s9 import check_review


def ref(record):
    return dict(id=record["id"], version=record["version"], type=record["type"], sha256=digest(record))


def bind(candidate, qa, review):
    """Recompute the entire downstream chain to isolate semantic failures."""
    qa.update(candidate_hash=digest(candidate), upstream=[ref(candidate)])
    review.update(candidate_hash=digest(candidate), qa_hash=digest(qa), upstream=[ref(qa), ref(candidate)])
    return dict(trusted_qa_hash=digest(qa), trusted_review_hash=digest(review))


def scenario(medium="print"):
    spec = json.loads((ROOT / "examples" / f"fictional-{medium}.json").read_bytes())
    common = dict(version="0.3", approved_spec_hash=digest(spec))
    # Only the candidate fields used by this validator. A0 checks full structure and bytes.
    path = "map.pdf" if medium == "print" else "index.html"
    candidate = dict(common, id="sample", type="candidate-manifest", created_at="2026-01-01T01:00:00Z",
                     attempt_id="original", artifacts=[dict(path=path, sha256="f"*64)])
    dimensions = dict(GEO="geographic_integrity", PRT="cartographic_craft", VIS="aesthetic_quality",
                      WEB="communication_effectiveness", SRC="cross_cutting", RUN="cross_cutting",
                      DEL="cross_cutting")
    checks = [dict(id=key, dimension=dimensions[key[:3]], severity="blocking", expected="A",
                   observed="A", tolerance="exact", evidence_ref=path, verdict="pass",
                   applicability_reason=None) for key in spec["acceptance_checks"]]
    qa = dict(common, id="report", type="qa-report", created_at="2026-01-01T01:00:01Z",
              evaluator_version="a6-test", checks=checks, critiques=[], human_review_refs=[])
    review = dict(common, id="decision", type="review-decision", created_at="2026-01-01T01:00:02Z",
                  reviewer="Human test double", reviewer_role="owner", scope="benchmark",
                  decision="approve", reasons=["Exercise contract linkage"], unresolved_advisory_issues=[])
    return spec, candidate, qa, review, bind(candidate, qa, review)


class ReviewBindings(TestCase):
    def test_pin_and_authority_are_separate_from_json(self):
        spec, candidate, qa, review, pins = scenario()
        check_review(spec, candidate, qa, review, **pins)
        for key in pins:
            with self.subTest(pin=key), self.assertRaises(ValueError):
                check_review(spec, candidate, qa, review, **(pins | {key: None}))
        for field, value in (("reviewer", "Other identity"), ("scope", "release"),
                             ("reasons", ["Changed the reasoning"])):
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_review(spec, candidate, qa, review | {field: value}, **pins)
        qa["checks"][0]["observed"] = "Rewritten finding"
        rebound = bind(candidate, qa, review)
        with self.assertRaises(ValueError):
            check_review(spec, candidate, qa, review, **(pins | {"trusted_review_hash": rebound["trusted_review_hash"]}))

    def test_repaired_candidate_or_changed_scope_requires_fresh_evidence(self):
        spec, candidate, qa, review, pins = scenario()
        for changed in (candidate | {"attempt_id": "repair"}, candidate | {"artifacts": []}):
            with self.assertRaises(ValueError):
                check_review(spec, changed, qa, review, **pins)
        with self.assertRaises(ValueError):
            check_review(spec | {"audience": "new audience"}, candidate, qa, review, **pins)
        old = deepcopy(review)
        qa["id"] = "new-report"
        fresh = bind(candidate, qa, review)
        with self.assertRaises(ValueError):
            check_review(spec, candidate, qa, old, **(fresh | {"trusted_review_hash": digest(old)}))

    def test_rehash_cannot_bypass_required_observations(self):
        for medium in ("print", "web"):
            spec, candidate, qa, review, _ = scenario(medium)
            rows = qa["checks"]
            for changes in (dict(verdict="unverified"), dict(verdict="fail"),
                            dict(verdict="not_applicable", applicability_reason="producer exception"),
                            dict(id="NEW-01"), dict(dimension="cartographic_craft"),
                            dict(severity="advisory"), dict(observed=" "), dict(observed=" Unknown "),
                            dict(evidence_ref="ghost.pdf")):
                with self.subTest(medium=medium, changes=changes), self.assertRaises(ValueError):
                    altered = qa | {"checks": [rows[0] | changes, *rows[1:]]}
                    check_review(spec, candidate, altered, review, **bind(candidate, altered, review))
            for altered_rows in (rows[1:], rows + [rows[0]], [*rows[:-1], rows[0]]):
                with self.assertRaises(ValueError):
                    altered = qa | {"checks": altered_rows}
                    check_review(spec, candidate, altered, review, **bind(candidate, altered, review))
            del spec["acceptance_checks"][0]
            for record in (candidate, qa, review):
                record["approved_spec_hash"] = digest(spec)
            qa["checks"] = rows[1:]
            with self.assertRaises(ValueError):
                check_review(spec, candidate, qa, review, **bind(candidate, qa, review))

    def test_human_rejection_and_repair_preserve_failed_observations(self):
        spec, candidate, qa, review, _ = scenario("web")
        qa["checks"][0].update(verdict="fail", observed="B")
        for decision in ("reject", "repair"):
            review["decision"] = decision
            check_review(spec, candidate, qa, review, **bind(candidate, qa, review))
        qa["checks"][0].update(verdict="not_applicable", applicability_reason=None)
        with self.assertRaises(ValueError):
            check_review(spec, candidate, qa, review, **bind(candidate, qa, review))

    def test_advisory_finding_requires_valid_reference_and_human_judgment(self):
        spec, candidate, qa, review, _ = scenario()
        qa["critiques"] = [dict(finding_id="label", region_or_element="Route", evidence="First sheet",
                                detection="Faint label", proposed_cause="Color", confidence=None,
                                repair_suggestion="Increase contrast", uncertainty="Needs paper proof",
                                reviewer_model_version="test-double")]
        review["unresolved_advisory_issues"] = ["label"]
        check_review(spec, candidate, qa, review, **bind(candidate, qa, review))
        for changes in (dict(reviewer_role="model"), dict(reviewer=" "), dict(reasons=[" "]),
                        dict(created_at="2025-01-01T00:00:00Z"), dict(unresolved_advisory_issues=["absent"]),
                        dict(id=qa["id"]), dict(decision="override")):
            altered = review | changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check_review(spec, candidate, qa, altered, **bind(candidate, qa, altered))
        qa["critiques"].append(qa["critiques"][0])
        with self.assertRaises(ValueError):
            check_review(spec, candidate, qa, review, **bind(candidate, qa, review))

    def test_even_pinned_reviews_must_point_to_the_correct_upstream_versions(self):
        spec, candidate, qa, review, pins = scenario()
        for changes in (dict(version="0.2"), dict(id="unrelated"), dict(sha256="0"*64)):
            altered = review | {"upstream": [ref(qa) | changes, ref(candidate)]}
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check_review(spec, candidate, qa, altered, **(pins | {"trusted_review_hash": digest(altered)}))

    def test_report_cannot_assert_its_own_acceptance_or_link_forward(self):
        spec, candidate, qa, review, _ = scenario()
        for changes in (dict(accepted=True), dict(human_review_refs=[review["id"]]),
                        dict(created_at="2026-02-30T00:00:00Z")):
            altered = qa | changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check_review(spec, candidate, altered, review, **bind(candidate, altered, review))

    def test_rehash_does_not_create_unknown_capability(self):
        spec, candidate, qa, review, _ = scenario()
        spec["acceptance_checks"].append("NEW-01")
        for record in (candidate, qa, review):
            record["approved_spec_hash"] = digest(spec)
        qa["checks"].append(qa["checks"][0] | {"id": "NEW-01"})
        with self.assertRaises(ValueError):
            check_review(spec, candidate, qa, review, **bind(candidate, qa, review))
