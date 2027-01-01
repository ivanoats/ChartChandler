"""Test the public preview allowlist against real archived worker checkpoints."""
import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from chart_chandler.api import create_app
from chart_chandler.contracts import ROOT
from chart_chandler.runner import Runner


class RepairPreviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        worker = Runner(self.root)
        spec = json.loads((ROOT / "examples/synthetic-print.json").read_bytes())
        spec["acceptance_checks"] = ["LBL-01"]
        self.job = worker.enqueue(spec, {"max_cost_usd": 0})

        def plan(spec, inputs, out):
            (out/"plan.json").write_text("{}")

        def render(spec, inputs, out, *, repair=None):
            number = str(repair["attempt"] if repair else 0)
            for filename in ("atlas.pdf", "index.html", "map.png", "brief.json", "data.geojson",
                             "page-00.png", "page-07.png", "run.json", "private.json", "evaluation.json"):
                (out/filename).write_text(number)
            (out/"atlas.json").write_text(json.dumps({"number": int(number)}))
            for page in range(1, 7):
                (out/f"page-{page:02}.png").write_text(number)
            (out/"assets").mkdir()
            for name in ("map.js", "licenses.txt", "private.txt"):
                (out/"assets"/name).write_text(number)

        def evaluate(spec, inputs, out):
            number = (inputs["render"]/"page-01.png").read_text()
            check = dict(id="LBL-01", severity="blocking", verdict="fail",
                         expected="no overlaps", observation=f"collision {number}",
                         evidence="labels", tolerance="none")
            return dict(version="0.1", accepted=False, checks=[check])

        self.state = worker.run(self.job, dict(source=plan, design=plan, render=render, evaluate=evaluate),
                                verify=lambda *_: True, repair=lambda s, r, n: {"attempt": n})
        self.assertEqual(self.state["state"], "BLOCKED")
        self.client = TestClient(create_app(ROOT / "spec/mapspec.schema.json", self.root/"drafts.sqlite3"),
                                 base_url="http://localhost")
        self.addCleanup(self.client.close)
        self.url = f"/v1/jobs/{self.job}/preview/"

    def test_preview_uses_each_render_and_its_own_evaluation(self):
        for i, prefix in enumerate(("prior-0/", "prior-1/", "")):
            for name, media in (("page-01.png", "image/png"), ("page-06.png", "image/png"),
                                ("atlas.pdf", "application/pdf"), ("index.html", "text/html")):
                response = self.client.get(self.url + prefix + name)
                self.assertEqual(response.text, str(i))
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertEqual(response.headers["x-content-type-options"], "nosniff")
                self.assertEqual(response.headers["content-type"].split(";")[0], media)
                self.assertEqual(response.headers.get("content-security-policy"),
                                 "sandbox allow-scripts" if media == "text/html" else None)
            self.assertEqual(self.client.get(self.url + prefix + "atlas.json").json(), {"number": i})
            report = self.client.get(self.url + prefix + "evaluation.json").json()
            self.assertEqual(report["checks"][0]["observation"], f"collision {i}")
        for legacy in ("map.png", "brief.json", "data.geojson", "assets/map.js", "assets/licenses.txt"):
            self.assertEqual(self.client.get(self.url + legacy).text, "2")

    def test_deny_unlisted_files_even_when_present_in_manifest(self):
        for asset in ("assets/private.txt", "prior-0/assets/licenses.txt",
                      "prior-0/private.json", "prior-0/brief.json", "prior-1/map.png", "prior-0/assets/map.js",
                      "prior-1/run.json", "prior-0/data.geojson", "page-00.png", "prior-1/page-07.png",
                      "page-07.png", "prior-2/index.html", "prior-0/prior-1/index.html", "run.json",
                      "private.json", "prior-0/%2e%2e/atlas.pdf", "prior-1/%5Cindex.html"):
            with self.subTest(asset=asset):
                self.assertEqual(self.client.get(self.url + asset).status_code, 404)
        self.assertEqual(self.client.post(self.url + "prior-0/index.html").status_code, 405)

    def test_missing_or_tampered_prior_fails_closed(self):
        for stage, name in [("render-0", "page-01.png"), ("evaluate-0", "evaluation.json")]:
            path = self.root / self.state["outputs"][stage] / name
            path.write_text("tampered")
            self.assertEqual(self.client.get(self.url + "prior-0/" + name).status_code, 404)
            self.assertEqual(self.client.get(self.url + name).status_code, 200)
        self.assertEqual(self.client.get(self.url + "prior-0/page-02.png").text, "0")
