"""Read-only tests for independently measured benchmark evidence."""
from pathlib import Path
import os
import shutil
import sqlite3
import tempfile
import unittest

from chart_chandler.evaluate.benchmark import _events, compare_benchmarks


TRACE = [
    ("APPROVED", "queued"), ("SOURCING", "start"), ("SOURCING", "checkpoint"),
    ("DESIGNING", "start"), ("DESIGNING", "checkpoint"), ("RENDERING", "start"),
    ("RENDERING", "recover"), ("RENDERING", "checkpoint"), ("EVALUATING", "start"),
    ("EVALUATING", "checkpoint"), ("BLOCKED", "independent checks incomplete or failed"),
]


class LedgerTests(unittest.TestCase):
    def test_skip_and_duplicate_rejected(self):
        _events(TRACE, True)
        _events(TRACE[:6] + TRACE[7:], False)
        for bad in [TRACE[:6] + TRACE[7:], TRACE[:6] + TRACE[5:], TRACE[:8] + TRACE[10:],
                    TRACE + [("PACKAGED", "false completion")]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _events(bad, True)

    def test_missing_jobs_block(self):
        with tempfile.TemporaryDirectory() as temp:
            result = compare_benchmarks(Path(temp), Path(temp))
            self.assertFalse(result["accepted"])
            self.assertEqual([c["verdict"] for c in result["checks"]],
                             ["fail", "unverified", "unverified", "unverified"])


@unittest.skipUnless(os.getenv("CHART_PRINT_RUNS") and os.getenv("CHART_WEB_RUNS"),
                     "Set CHART_PRINT_RUNS and CHART_WEB_RUNS to completed benchmark directories")
class RealBenchmarks(unittest.TestCase):
    def setUp(self):
        self.printed = Path(os.environ["CHART_PRINT_RUNS"])
        self.web = Path(os.environ["CHART_WEB_RUNS"])

    def test_recheck_real_jobs_without_touching_reports(self):
        paths = [p for d in [self.printed, self.web] for p in d.rglob("evaluation.json")]
        self.assertEqual(len(paths), 4)
        original = [p.read_bytes() for p in paths]
        result = compare_benchmarks(self.printed, self.web)
        self.assertFalse(result["accepted"])
        self.assertEqual({c["id"]: c["verdict"] for c in result["checks"]},
                         {"RUN-01":"pass", "GEO-02":"pass", "GEO-03":"pass", "VIS-01":"unverified"},
                         result)
        self.assertEqual(original, [p.read_bytes() for p in paths])

    def test_reject_missing_recovery_even_if_summary_claims_success(self):
        with tempfile.TemporaryDirectory() as temp:
            clone = shutil.copytree(self.printed, Path(temp) / "copy")
            db = sqlite3.connect(clone / "jobs.sqlite3")
            try:
                with db:
                    db.execute("UPDATE events SET detail='start' WHERE detail='recover'")
            finally:
                db.close()
            check = compare_benchmarks(clone, self.web)["checks"][0]
            self.assertEqual(check["verdict"], "fail")
            self.assertIn("event trace", check["observation"])

    def test_reject_changed_product_even_when_report_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            clone = shutil.copytree(self.printed, Path(temp) / "copy")
            next(clone.rglob("map.pdf")).write_bytes(b"changed")
            check = compare_benchmarks(clone, self.web)["checks"][0]
            self.assertEqual(check["verdict"], "fail")
            self.assertIn("Changed render artifacts", check["observation"])
