"""Integration check for read-only pending exports from verified print and web jobs."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from chart_chandler.contracts import ROOT, digest
from chart_chandler.evaluate.review import _binding
from chart_chandler.s9 import check_pending
from scripts.benchmark_records import load_job, project


@skipUnless(os.getenv("CHART_PRINT_RUNS") and os.getenv("CHART_WEB_RUNS"), "Needs completed sibling ledgers")
class PendingExportTests(TestCase):
    def test_pending_is_complete_and_cannot_supply_a_decision(self):
        roots = {m: Path(os.environ[f"CHART_{m.upper()}_RUNS"]) for m in ("print", "web")}
        jobs, _ = _binding(roots["print"], roots["web"])
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for binding in jobs:
            root = roots[binding["medium"]]
            with TemporaryDirectory() as tmp, self.subTest(job=binding["id"]):
                dest = Path(tmp)/"pending"
                row = project(root, binding, dest, now)
                docs = {p.stem:json.loads(p.read_bytes()) for p in dest.glob("*.json")}
                self.assertEqual(len(docs), 8)
                self.assertEqual({k:digest(d) for k, d in docs.items()}, row["records"])
                self.assertFalse({"review-decision", "run-manifest"} & docs.keys())
                spec, approval, original, art = load_job(root, binding)
                values = [(r["id"],r["verdict"]) for r in docs["qa-report"]["checks"]]
                self.assertEqual(values, [(r["id"],r["verdict"]) for r in original["checks"]])
                options = dict(original=original, root=ROOT, artifacts=art, references=dest/"references")
                altered = deepcopy(docs)
                altered["qa-report"]["checks"][0]["observed"] = "Rewritten"
                with self.assertRaisesRegex(ValueError, "Pending observations"):
                    check_pending(spec, approval, altered, **options)
                for extra in ({"review-decision":{}}, {"run-manifest":{}}):
                    with self.assertRaises(ValueError):
                        check_pending(spec, approval, docs | extra, **options)
                (dest/"references"/"style.json").write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    check_pending(spec, approval, docs, **options)
