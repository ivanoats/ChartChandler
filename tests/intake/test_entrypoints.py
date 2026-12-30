import io
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from chart_chandler.api import create_app
from chart_chandler.cli import main
from chart_chandler.contracts import ROOT
from chart_chandler.intake import propose


class IntakeEntryPoints(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.client = self.enterContext(TestClient(
            create_app(ROOT / "spec/mapspec.schema.json", self.folder / "drafts.db"),
            base_url="http://127.0.0.1"))
        self.file = ROOT / "examples/intake/workshop.json"

    def cli(self, *args, stdin=b""):
        out, err = io.StringIO(), io.StringIO()
        with (patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.folder / "unused")),
              patch.object(sys, "argv", ["chart-chandler", "propose", *map(str, args)]),
              patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin))),
              redirect_stdout(out), redirect_stderr(err)):
            code = main()
        self.assertFalse((self.folder / "unused").exists())
        return code, out.getvalue(), err.getvalue()

    def test_same_result_without_creating_a_draft_or_job(self):
        for path, status in [(self.file, 0), (self.file.with_name("district.json"), 0),
                             (self.file.with_name("conflict.json"), 1)]:
            code, stdout, _ = self.cli(path)
            self.assertEqual(code, status)
            expected = propose(json.loads(path.read_bytes()))
            self.assertEqual(json.loads(stdout), expected)
            response = self.client.post("/v1/proposals", json=expected["answers"])
            self.assertEqual(response.json(), expected)
            self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(self.client.get("/v1/drafts").json(), [])
        self.assertEqual(self.client.get("/v1/recent").json(), [])

    def test_html_is_explicit_and_exclusive(self):
        dest = self.folder / "review.html"
        code, out, _ = self.cli("-", "--html", dest, stdin=b"{}")
        self.assertEqual((code, json.loads(out)["status"]), (1, "needs_input"))
        before = dest.read_bytes()
        self.assertIn(b"More information needed", before)
        self.assertEqual(self.cli(self.file, "--html", dest)[0], 2)
        self.assertEqual(dest.read_bytes(), before)

    def test_request_limits(self):
        for raw in [b"1e9999", b"NaN", b'{"purpose":1,"purpose":2}', b'{"a":', b" "*65537, b"\xff"]:
            with self.subTest(raw=raw[:30]):
                self.assertEqual(self.cli("-", stdin=raw)[0], 2)
                res = self.client.post("/v1/proposals", content=raw, headers={"Content-Type":"application/json"})
                self.assertEqual(res.status_code, 413 if len(raw) > 65536 else 422)
        for headers in [{"Origin":"http://localhost"}, {"Sec-Fetch-Site":"same-origin"},
                        {"X-Forwarded-Host":"localhost"}, {"Host":"invalid.test"}]:
            self.assertEqual(self.client.post("/v1/proposals", json={}, headers=headers).status_code, 403)
        self.assertEqual(self.client.post("/v1/proposals", content=b"{}").status_code, 415)
