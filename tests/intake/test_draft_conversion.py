"""Use the real review boundary without approving or enqueuing a job."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from chart_chandler.api import create_app
from chart_chandler.cli import main
from chart_chandler.contracts import ROOT, canonical, digest
from chart_chandler.intake import propose


class ConversionTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CHART_CHANDLER_ROOT=str(self.root)))
        self.proposal = propose(json.loads((ROOT/"examples/intake/workshop.json").read_bytes()))
        self.source = self.root / "proposal.json"
        self.output = self.root / "drafts"
        self.source.write_bytes(canonical(self.proposal))

    def invoke(self, *args, code=0):
        output = io.StringIO()
        with (patch.object(sys, "argv", ["chart-chandler", *map(str, args)]),
              redirect_stdout(output), redirect_stderr(io.StringIO())):
            self.assertEqual(main(), code)
        return json.loads(output.getvalue()) if not code else None

    def test_no_implicit_registration_and_no_overwrites(self):
        cmd = ("proposal-drafts", self.source, "--output", self.output)
        result = self.invoke(*cmd)
        self.assertEqual(result["proposal_sha256"], digest(self.proposal))
        self.assertFalse((self.root/"runs").exists())
        self.assertEqual(len(result["drafts"]), 2)
        for row in result["drafts"]:
            file = Path(row["file"])
            draft = json.loads(file.read_bytes())
            self.assertEqual(draft["version"], "0.2")
            self.assertEqual(row["spec_sha256"], digest(draft))
            entry = self.invoke("draft", file)
            self.assertEqual(entry["state"], "NEEDS_APPROVAL")
            self.assertEqual(entry["spec"], draft)
            for change in (dict(status="approved"), dict(audience="New audience")):
                file.write_bytes(canonical(draft | change))
                self.invoke("draft", file, code=2)
            self.invoke(*cmd, code=2)
            self.assertEqual(json.loads(file.read_bytes())["audience"], "New audience")

    def test_only_reproducible_proposals_can_convert(self):
        self.source.write_bytes(canonical(dict(self.proposal, alternatives=[])))
        self.invoke("proposal-drafts", self.source, "--output", self.output, code=2)
        self.assertFalse(self.output.exists())
        with TestClient(create_app(ROOT/"spec/mapspec.schema.json", self.root/"db.sqlite3"),
                        base_url="http://localhost") as api:
            path = "/v1/proposal-drafts"
            self.assertEqual(api.post(path, headers={"origin":"http://localhost"}, json=self.proposal).status_code, 403)
            self.assertEqual(api.post(path, json=dict(self.proposal, alternatives=[])).status_code, 422)
            for name in ("district", "conflict"):
                answers = json.loads((ROOT/f"examples/intake/{name}.json").read_bytes())
                self.assertEqual(api.post(path, json=propose(answers)).status_code, 422)
            docs = api.post(path, json=self.proposal).json()["drafts"]
            self.assertEqual([d["medium"] for d in docs], ["print", "web"])
            self.assertEqual(api.post("/v1/drafts", json=docs[0] | {"purpose":"Different"}).status_code, 422)
            self.assertEqual(api.get("/v1/drafts").json(), [])
            self.assertEqual(api.get("/v1/recent").json(), [])
