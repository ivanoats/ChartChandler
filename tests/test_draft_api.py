import copy
import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient
from chart_chandler.api import create_app

ROOT = Path(__file__).resolve().parents[1]

class DraftApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "drafts.db"
        self.schema = ROOT / "spec/mapspec.schema.json"
        self.client = TestClient(create_app(self.schema, self.db), base_url="http://localhost")
        self.spec = json.loads((ROOT / "examples/synthetic-print.json").read_text())
        self.spec["status"] = "draft"

    def test_persist_across_restart(self):
        response = self.client.post("/v1/drafts", json=self.spec)
        self.assertEqual(response.status_code, 201)
        item = response.json()
        self.assertEqual(item["state"], "NEEDS_APPROVAL")
        self.assertEqual(len(item["spec_sha256"]), 64)
        restarted = TestClient(create_app(self.schema, self.db), base_url="http://localhost")
        self.assertEqual(restarted.get("/v1/drafts/" + item["id"]).json(), item)
        self.assertEqual(restarted.get("/v1/drafts").json(), [item])

    def test_no_execution_or_approval(self):
        self.spec["status"] = "approved"
        self.assertEqual(self.client.post("/v1/drafts", json=self.spec).status_code, 422)
        self.assertFalse(self.client.get("/health").json()["execution_enabled"])
        self.assertEqual(self.client.post("/v1/jobs").status_code, 404)

    def test_schema_and_unknown_record(self):
        del self.spec["title"]
        self.assertEqual(self.client.post("/v1/drafts", json=self.spec).status_code, 422)
        self.assertEqual(self.client.get("/v1/drafts/missing").status_code, 404)

    def test_cross_origin_and_host_rejected(self):
        self.assertEqual(self.client.post("/v1/drafts", json=self.spec, headers={"Origin": "https://example.invalid"}).status_code, 403)
        self.assertEqual(self.client.get("/health", headers={"Host": "example.invalid"}).status_code, 403)

    def test_hash_changes_with_content(self):
        a = self.client.post("/v1/drafts", json=self.spec).json()
        changed = copy.deepcopy(self.spec)
        changed["title"] = "Another brief"
        b = self.client.post("/v1/drafts", json=changed).json()
        self.assertNotEqual(a["spec_sha256"], b["spec_sha256"])
