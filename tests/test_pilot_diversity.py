"""Public operator integration tests. No held-out tasks or answers required."""
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from chart_chandler import cli, pilot, pilot_diversity
from chart_chandler.contracts import canonical


class OperatorTests(TestCase):
    def setUp(self):
        self.parent = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.parent / "trial #1"
        self.root.mkdir()
        (self.root / "manifest.json").write_bytes(b"{}")

    def test_refuse_before_export_or_opening_a_registry(self):
        args = ["chart-chandler", "pilot-diversity", str(self.root), "--sha256", "0"*64]
        with patch.object(sys, "argv", args), redirect_stderr(StringIO()) as errors, \
                patch.object(cli, "Factory", side_effect=AssertionError):
            self.assertEqual(cli.main(), 2)
        self.assertIn("Unexpected rehearsal manifest", errors.getvalue())
        self.assertEqual(list(self.parent.iterdir()), [self.root])

    def test_unsealed_or_changed_file_prevents_measurement(self):
        raw = canonical({"version": "s13-rehearsal-6", "files": {}})
        (self.root / "manifest.json").write_bytes(raw)
        (self.root / "extra").write_text("changed")
        with self.assertRaisesRegex(ValueError, "Changed rehearsal evidence"):
            pilot.diversity(self.root, sha256(raw).hexdigest())
        self.assertEqual(list(self.parent.iterdir()), [self.root])

    def test_only_scored_final_candidates_reach_sibling_report(self):
        factory = Mock()
        factory.jobs.runs = self.root / "operator/registry"
        factory.jobs.status.side_effect = lambda job: {"outputs": {
            "source": job+"/source", "render": job+"/final", "render-0": job+"/rejected"}}
        briefs, records, specs = [], [], {}
        for key, edition in zip("abc", ("field", "classic", "practice"), strict=True):
            briefs.append(dict(id=key, task="control", practice=key == "c", edition=edition, scale=25000,
                               sources=[dict(uri="fixtures/synthetic.geojson", sha256="d"*64)]))
            records.append(dict(brief=key, sheets=["page-01.png"], binding=dict(
                job_id=key, candidate_sha256=key*64, artifacts={"page-01.png": "a"*64})))
            specs[key] = dict(title="Private text")
        protocol = dict(version="s13-plan-6", briefs=briefs)
        marks = dict(palette=dict(ink="#111111"), pages=[
            dict(frame=[.1, .1, .9, .9], shape="round", labels={"stop": [.6, .5]}, symbols={"stop": [.5, .5]})])
        before = pilot._hashes(self.root)
        with patch.object(pilot_diversity, "measure", return_value=marks) as measure:
            report = pilot_diversity.analyze(factory, "f"*64, protocol, specs, records)
        self.assertEqual([c.args[1].relative_to(factory.jobs.runs).as_posix()
                          for c in measure.call_args_list], ["a/final", "b/final"])
        self.assertEqual(set(report["editions"]), {"a", "b"})
        first, second = (pilot_diversity.write(self.root, report) for _ in range(2))
        self.assertEqual(pilot._hashes(self.root), before)
        self.assertFalse(first["accepted"])
        self.assertEqual((first["briefs"], first["candidates"], first["pairs"]), (1, 2, 1))
        self.assertNotEqual(first["report"], second["report"])
        for key in ("report", "measurements"):
            path = Path(first[key])
            self.assertEqual(path.parent.parent, self.parent)
            self.assertEqual(path.read_bytes(), Path(second[key]).read_bytes())
            self.assertNotIn("Private text", path.read_text())
        self.assertEqual(json.loads(Path(first["measurements"]).read_bytes()), report)
        page = Path(first["report"]).read_text()
        self.assertIn("../trial%20%231/operator/registry/a/final/atlas.pdf", page)
        self.assertIn("Synthetic · control</a>", page)
        self.assertIn(">Shape</th>", page)
        self.assertIn("Exact sheets", page)
        self.assertIn("1 effective design</b>", page)
        self.assertNotIn("Every pair already differs", page)
        self.assertNotIn("decks/", page)

        briefs[1]["scale"] = 50000
        with patch.object(pilot_diversity, "measure", return_value=marks), self.assertRaisesRegex(
                ValueError, "Mixed scales for task control at brief b"):
            pilot_diversity.analyze(factory, "f"*64, protocol, specs, records)
