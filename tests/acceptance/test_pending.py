"""A6 tests for the read-only projection of verified synthetic jobs."""
from copy import deepcopy
import json
from unittest import TestCase

from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate.pending import pending_report


STAMP = "2026-01-01T00:00:01Z"


def fixture(medium="print"):
    spec = json.loads((ROOT / "examples" / f"fictional-{medium}.json").read_bytes())
    linked = dict(type="design-plan", version="0.3", id="design", sha256="1"*64)
    candidate = dict(type="candidate-manifest", version="0.3", id="candidate", created_at=STAMP,
                     approved_spec_hash=digest(spec), upstream=[linked], medium=medium,
                     run_id="run", attempt_id="attempt", selection=dict(design_id="design", reason="test"),
                     exploration_seed=1, render_seed=2, adapter="pyqgis" if medium == "print" else "maplibre",
                     tools=[dict(id="test", revision="1")], fonts=[dict(id="test", revision="1")],
                     artifacts=[dict(path=key, sha256="0"*64) for key in ("run.json", "test.pdf")],
                     status="candidate")
    pending = {"VIS-01", "RUN-01"} | ({"GEO-03"} if medium == "web" else set())
    original = dict(version="0.1", accepted=False, checks=[
        dict(id=key, severity="blocking", evidence="test.pdf" if key == "GEO-02" else "browser",
             expected="target", observation="measured", tolerance="exact",
             verdict="unverified" if key in pending else "pass") for key in spec["acceptance_checks"]])
    return spec, candidate, original


class PendingTests(TestCase):
    def test_individual_verdicts_and_candidate_binding(self):
        for medium in ("print", "web"):
            spec, candidate, original = fixture(medium)
            original["checks"][0]["verdict"] = "fail"
            copy = deepcopy(original)
            result = pending_report(spec, candidate, original, created_at=STAMP)
            self.assertEqual(original, copy)
            self.assertNotIn("accepted", result)
            self.assertEqual(result["candidate_hash"], digest(candidate))
            self.assertEqual(result["human_review_refs"], [])
            self.assertEqual([c["verdict"] for c in original["checks"]], [c["verdict"] for c in result["checks"]])
            for row in result["checks"]:
                self.assertEqual(row["evidence_ref"], "test.pdf" if row["id"] == "GEO-02" else "run.json")

    def test_incomplete_or_promoted_records_fail(self):
        spec, candidate, original = fixture("web")
        rows = original["checks"]
        for patch in (dict(accepted=True), dict(checks=rows[:-1]), dict(checks=[*rows[:-1], rows[0]]),
                      dict(checks=[rows[0] | {"severity": "advisory"}, *rows[1:]]),
                      dict(checks=[r | {"verdict": "pass"} if r["id"] == "GEO-03" else r for r in rows])):
            with self.assertRaises(ValueError):
                pending_report(spec, candidate, original | patch, created_at=STAMP)
        for patch in (dict(approved_spec_hash="0"*64), dict(medium="print"), dict(artifacts=candidate["artifacts"][1:])):
            with self.assertRaises(ValueError):
                pending_report(spec, candidate | patch, original, created_at=STAMP)
        with self.assertRaises(ValueError):
            pending_report(spec, candidate, original, created_at="2025-01-01T00:00:00Z")
