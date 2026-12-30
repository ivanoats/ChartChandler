"""Counterexamples for synthetic atlas recovery evidence."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chart_chandler.evaluate.atlas_pair import _events, _report, compare_pair


class AtlasPairTests(unittest.TestCase):
    def test_only_the_first_repaired_render_may_recover(self):
        events = [("APPROVED", "queued")]
        for state in ("SOURCING", "DESIGNING", "RENDERING", "EVALUATING"):
            events.extend([(state, "start"), (state, "checkpoint")])
        cycle = [("RENDERING", "repair"), ("RENDERING", "start"), ("RENDERING", "checkpoint"),
                 ("EVALUATING", "start"), ("EVALUATING", "checkpoint")]
        clean = events + cycle * 2 + [("BLOCKED", "independent checks incomplete or failed")]
        _events(clean, 2, False)
        with self.assertRaises(ValueError):
            _events(clean, 2, True)
        for position in (6, 11, 16):
            candidate = clean.copy()
            candidate.insert(position, ("RENDERING", "recover"))
            if position == 11:
                _events(candidate, 2, True)
            else:
                with self.assertRaises(ValueError):
                    _events(candidate, 2, True)
            with self.assertRaises(ValueError):
                _events(candidate, 2, False)

    def test_only_archived_label_failures_are_eligible(self):
        checks = {"LBL-01":"fail", "GEO-02":"pass", "VIS-01":"unverified", "RUN-01":"unverified"}
        report = dict(version="0.1", accepted=False, checks=[
            dict(id=k, verdict=v, severity="blocking", expected="required", tolerance="exact",
                 observation="read", evidence="test") for k, v in checks.items()])
        required = set(checks)
        _report(report, required, False)
        with self.assertRaises(ValueError):
            _report(report, required, True)
        for i, verdict in enumerate(("pass", "fail", "pass", "pass")):
            wrong = deepcopy(report)
            wrong["checks"][i]["verdict"] = verdict
            with self.assertRaises(ValueError):
                _report(wrong, required, False)
        report["checks"][0]["verdict"] = "pass"
        _report(report, required, True)
        with self.assertRaises(ValueError):
            _report(dict(report, accepted=True), required, True)
        report["checks"].append(report["checks"][0])
        with self.assertRaises(ValueError):
            _report(report, required, True)

    def test_duplicate_ids_and_unsafe_paths_are_refused(self):
        with TemporaryDirectory() as d:
            for job in ("b"*32, "../jobs.sqlite3", "Z"*32):
                with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
                    compare_pair(Path(d), {"print":["a"*32, "b"*32], "web":["c"*32, job]})
            self.assertEqual(list(Path(d).iterdir()), [])
