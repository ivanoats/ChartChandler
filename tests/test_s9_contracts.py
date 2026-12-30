"""Offline S9 fixtures. All decisions and payloads here are test doubles."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from chart_chandler.approval import Approvals
from chart_chandler.contracts import ROOT, digest, validate, validator
from chart_chandler.data import LICENSE, snapshot
from chart_chandler.s9 import INPUTS, STAGES, Evidence, check_bundle
from chart_chandler.store import DraftStore

START = "2026-01-01T00:00:00Z"
STAMP = "2026-01-01T00:00:01Z"


def bind(documents, approval):
    # Simulate all downstream hashes being rewritten, including the journal.
    for kind, parents in INPUTS.items():
        row = documents[kind]
        row["upstream"] = []
        for parent in parents:
            obj = approval if parent == "approval" else documents[parent]
            row["upstream"].append(dict(type=parent, id=obj["id"], version=obj["version"], sha256=digest(obj)))
        if kind in ("qa-report", "review-decision"):
            row["candidate_hash"] = digest(documents["candidate-manifest"])
        if kind == "review-decision":
            row["qa_hash"] = digest(documents["qa-report"])
        if kind == "run-manifest":
            row["stages"] = [dict(stage=stage, sha256=digest(documents[key]), idempotency_key=digest([stage, key]))
                             for stage, key in STAGES.items()]
    return Evidence(*(digest(documents[k]) for k in ("style-profile", "candidate-manifest", "qa-report",
                                                    "review-decision", "run-manifest")), scope="benchmark")


def payload(folder, name, raw):
    (folder/name).parent.mkdir(exist_ok=True)
    (folder/name).write_bytes(raw)
    return dict(path=name, sha256=sha256(raw).hexdigest())


def example(root, medium):
    print_map = medium == "print"
    spec = dict(json.loads((ROOT/"examples"/f"fictional-{medium}.json").read_bytes()), status="draft")
    authority = Approvals(DraftStore(root/"drafts.db"))
    entry = authority.store.create(spec)
    with patch("chart_chandler.approval.datetime") as clock:
        clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
        approval = authority.approve(entry["id"], entry["spec_sha256"], "Test double")
    pin, source = snapshot(spec)
    for name in ("artifacts", "references"):
        (root/name).mkdir()
    files = ([prefix + name for prefix in ("", "left/", "right/")
              for name in ("map.pdf", "map.png", "map.gpkg", "map.qgz")] if print_map
             else ["index.html", "data.geojson", "brief.json", "assets/main.js", "assets/main.css"])
    artifacts = [payload(root/"artifacts", name, source if name == "data.geojson" else b"S9 synthetic bytes")
                 for name in files]
    reference = payload(root/"references", "study.txt", b"Synthetic route spacing exercise")
    capabilities = (["pdf", "png", "qgz", "gpkg"] if print_map
                    else ["geojson", "offline", "keyboard_access", *spec["web"]["interaction"]])
    profile = spec["style"]["profile_id"]
    layout, units = ("spread", "pt") if print_map else ("viewport", "px")
    docs = {}

    def add(kind, **values):
        docs[kind] = dict(type=kind, version="0.3", id=kind, created_at=STAMP,
                          approved_spec_hash=digest(spec), **values)

    add("mapplan", medium=medium, task_clauses=["purpose"], stages=list(STAGES),
        assumptions=[], limits=deepcopy(spec["limits"]), capabilities=capabilities)
    add("intent-ledger", brief_clauses=[dict(id="purpose", audience_task=spec["purpose"],
        audience=spec["audience"], priority="essential", evidence="Brief", uncertainty="Synthetic")],
        decisions=[dict(id="style", clause_ids=["purpose"], subject_ref="route", choices=[profile],
                        selected=profile, reason="Emphasize route", sources=["synthetic"], author_role="planner",
                        exception=None, requires_reapproval=False)])
    source_row = {k: v for k, v in pin["source"].items() if k != "approval"}
    add("source-manifest", sources=[dict(source_row, permitted_use="local-synthetic-test")],
        crs="EPSG:4326", units="degrees", extent=pin["extent"], required_features=pin["features"],
        uncertainty_m=1, transformations=["EPSG:3395" if print_map else "EPSG:3857"], lineage=["synthetic"])
    add("reference-catalog", assets=[dict(reference, id="spacing", creator="Fixture team", origin="synthetic",
        license=LICENSE, permitted_use="local-synthetic-test", genre="route", scale=12500, region_or_element="route",
        positive="Distinct stops", negative="Crowded stops", principle="Separation", exceptions=[],
        reviewer="Test double", revision=1)])
    palette = [dict(id=k, color=v, role="focus" if k == "forest" else "context", order=i)
               for i, (k, v) in enumerate(spec["style"]["palette"].items())]
    add("style-profile", profile_id=profile, revision=1, scales=[12500], media=[medium], genre="route",
        palette=palette, encoding="nominal", typography=dict(family="Fixture", size=12, unit=units),
        symbols=[dict(id="trail", shape="line", color_id="forest")],
        layers=[dict(id="route", role="focus", priority=1, visible=True)], label_rule="required",
        generalization_limit_m=0, layouts=[layout], allowed_deviations=[], license=LICENSE,
        reference_hashes=[reference["sha256"]])
    add("design-plan", profile_revision=1, decision_ids=["style"], medium=medium, layers=[dict(
        id="route", source_id="synthetic", role="focus", field="id", symbol_id="trail", visible=True,
        generalization_m=0, rationale="Preserve synthetic geometry")], scale=12500, extent=deepcopy(pin["extent"]),
        layout=layout, legend=["route"], accessibility=["redundant-symbols", "keyboard"], capabilities=capabilities[:])
    tools = [dict(id="qgis" if print_map else "maplibre-gl", revision="test-only")]
    add("candidate-manifest", run_id="trial", attempt_id="original", selection=dict(
        design_id="design-plan", reason="Only design"), medium=medium, exploration_seed=1, render_seed=2,
        adapter="pyqgis" if print_map else "maplibre", tools=tools, fonts=[dict(id="Fixture", revision="test")],
        artifacts=artifacts, status="candidate")
    dimensions = dict(GEO="geographic_integrity", PRT="cartographic_craft", VIS="aesthetic_quality",
                      WEB="communication_effectiveness", SRC="cross_cutting", RUN="cross_cutting", DEL="cross_cutting")
    checks = [dict(id=k, dimension=dimensions[k.split("-")[0]], severity="blocking", expected="Synthetic",
                   observed="Synthetic", tolerance="Exact", evidence_ref=files[0], verdict="pass",
                   applicability_reason=None) for k in spec["acceptance_checks"]]
    add("qa-report", evaluator_version="test-only", checks=checks, critiques=[], human_review_refs=[])
    add("review-decision", reviewer="Test double", reviewer_role="owner", scope="benchmark", decision="approve",
        reasons=["Validate a simulated record"], unresolved_advisory_issues=[])
    add("run-manifest", run_id="trial", attempts=[dict(attempt_id="original", candidate_id="candidate-manifest",
        qa_id="qa-report", review_id="review-decision")], tools=deepcopy(tools), model=None, cost_usd=0,
        started_at=START, ended_at=STAMP, status="reviewed")
    pins = bind(docs, approval)
    kwargs = dict(authority=authority, evidence=pins, artifacts=root/"artifacts", references=root/"references")
    return spec, approval, docs, kwargs


def verify_group(name, corpus, valid, invalid):
    schema = json.loads((ROOT/"spec"/"v0.3"/(name+".schema.json")).read_bytes())
    cases = valid + invalid
    expected = [True]*len(valid)+[False]*len(invalid)
    python = [validator("v0.3/"+name).is_valid(item) for item in cases]
    if python != expected:
        raise AssertionError((name, [i for i, pair in enumerate(zip(python, expected)) if pair[0] != pair[1]]))
    corpus.append(dict(schema=schema, cases=cases))
    return expected


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.spec, self.approval, self.docs, self.options = example(self.root, "print")

    def test_parity(self):
        with tempfile.TemporaryDirectory() as temp:
            web = example(Path(temp), "web")[2]
        corpus, expected = [], []
        for name, value in self.docs.items():
            bad = [{k: v for k, v in value.items() if k != key} for key in value]
            bad.extend([value | {"script": "run()"}, value | {"version": "0.4"}, value | {"id": "../x"},
                        value | {"id": "bad\n"}, value | {"approved_spec_hash": "0"*63},
                        value | {"upstream": [value["upstream"][0] | {"script": "x"}]}])
            if name == "design-plan":
                bad.extend([value | {"scale": 0}, value | {"capabilities": ["python"]}])
            if name == "qa-report":
                bad.append(value | {"checks": [value["checks"][0] | {"dimension": "perfection"}]})
            if name == "candidate-manifest":
                for path in ("../map.pdf", "x/../map.pdf", "/tmp/a.pdf", "https://host/a.pdf", "a.pdf\n"):
                    bad.append(value | {"artifacts": [dict(path=path, sha256="a"*64)]})
            expected.append(verify_group(name, corpus, [value, web[name]], bad))
        result = subprocess.run(["node", "scripts/s9-parity.mjs"], cwd=ROOT, text=True, check=True,
                                input=json.dumps(corpus, allow_nan=False), capture_output=True)
        self.assertEqual(json.loads(result.stdout), expected)
        print(f"S9 parity: {sum(map(len, expected))} cases, {len(expected)} schemas")

    def test_both_media_are_records_only(self):
        self.assertIsNone(check_bundle(self.spec, self.approval, self.docs, **self.options))
        with tempfile.TemporaryDirectory() as temp:
            spec, approval, docs, kwargs = example(Path(temp), "web")
            self.assertIsNone(check_bundle(spec, approval, docs, **kwargs))
            docs["qa-report"]["checks"][0]["verdict"] = "fail"
            docs["review-decision"]["decision"] = "repair"
            docs["run-manifest"]["status"] = "blocked"
            kwargs["evidence"] = bind(docs, approval)
            self.assertIsNone(check_bundle(spec, approval, docs, **kwargs))
        self.assertEqual(self.options["authority"].store.get(self.approval["draft_id"])["state"], "NEEDS_APPROVAL")

    def test_approval_and_history(self):
        for change in ({"audience": "others"}, {"status": "approved"}, {"purpose": "a new map"}):
            with self.assertRaises(ValueError):
                check_bundle(self.spec | change, self.approval, self.docs, **self.options)
        for kind in self.docs:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                docs = deepcopy(self.docs)
                docs[kind]["upstream"][0]["sha256"] = "0"*64
                check_bundle(self.spec, self.approval, docs, **self.options)
        self.docs["candidate-manifest"]["attempt_id"] = "repaired"
        self.docs["run-manifest"]["attempts"][0]["attempt_id"] = "repaired"
        bind(self.docs, self.approval)
        with self.assertRaises(ValueError):
            check_bundle(self.spec, self.approval, self.docs, **self.options)

    def test_even_rehashed_semantic_faults_fail(self):
        changes = [
            ("intent-ledger", "brief_clauses", []), ("intent-ledger", "brief_clauses.0.audience", "other"),
            ("intent-ledger", "decisions.0.clause_ids", ["absent"]), ("intent-ledger", "decisions.0.requires_reapproval", True),
            ("intent-ledger", "decisions.0.selected", "other"), ("intent-ledger", "decisions.0.exception", "waiver"),
            ("mapplan", "limits.max_runtime_seconds", 10), ("mapplan", "capabilities", ["pdf"]),
            ("mapplan", "created_at", "2026-02-29T00:00:00Z"), ("mapplan", "id", "source-manifest"),
            ("style-profile", "typography.unit", "px"), ("style-profile", "media", ["web"]),
            ("style-profile", "palette.0.color", "#ffffff"), ("style-profile", "reference_hashes", ["a"*64]),
            ("style-profile", "symbols.0.color_id", "missing"), ("style-profile", "layers.0.visible", False),
            ("reference-catalog", "assets.0.license", "unknown"), ("source-manifest", "sources.0.uri", "rogue.geojson"),
            ("source-manifest", "sources.0.sha256", "1"*64), ("source-manifest", "units", "metres"),
            ("source-manifest", "required_features", ["route"]), ("source-manifest", "crs", "EPSG:3857"),
            ("design-plan", "decision_ids", ["absent"]), ("design-plan", "layers.0.visible", False),
            ("design-plan", "layers.0.source_id", "wrong"), ("design-plan", "layers.0.field", "eval(x)"),
            ("design-plan", "layers.0.generalization_m", 10), ("design-plan", "scale", 5000),
            ("design-plan", "legend", ["absent"]), ("design-plan", "extent.0", 40),
            ("design-plan", "capabilities", ["pdf"]), ("design-plan", "layout", "viewport"),
            ("candidate-manifest", "selection.design_id", "wrong"), ("candidate-manifest", "adapter", "maplibre"),
            ("candidate-manifest", "artifacts.0.path", "../map.pdf"), ("candidate-manifest", "status", "accepted"),
            ("qa-report", "checks.0.verdict", "unverified"), ("review-decision", "reviewer_role", "model"),
            ("review-decision", "scope", "release"), ("run-manifest", "attempts.0.qa_id", "old"),
            ("run-manifest", "cost_usd", 1), ("run-manifest", "status", "blocked"),
        ]
        for name, path, value in changes:
            with self.subTest(name=name, path=path), self.assertRaises(ValueError):
                docs = deepcopy(self.docs)
                target = docs[name]
                *parents, leaf = path.split(".")
                for field in parents:
                    target = target[int(field) if field.isdigit() else field]
                target[int(leaf) if leaf.isdigit() else leaf] = value
                pins = bind(docs, self.approval)
                check_bundle(self.spec, self.approval, docs, **(self.options | {"evidence": pins}))

    def test_relinked_material_changes(self):
        for case in ("task", "start", "scale", "ordinal", "sheet"):
            docs = deepcopy(self.docs)
            if case == "task":
                clauses = docs["intent-ledger"]["brief_clauses"]
                clauses.append(dict(clauses[0], id="other", audience_task="New task"))
                docs["intent-ledger"]["decisions"][0]["clause_ids"].append("other")
                docs["mapplan"]["task_clauses"].append("other")
            elif case == "start":
                docs["source-manifest"]["created_at"] = START
                docs["run-manifest"]["started_at"] = STAMP
            elif case == "scale":
                docs["design-plan"]["scale"] = 5000
                docs["style-profile"]["scales"].append(5000)
            elif case == "ordinal":
                docs["style-profile"]["encoding"] = "ordinal"
            elif case == "sheet":
                docs["candidate-manifest"]["artifacts"].pop()
            pins = bind(docs, self.approval)
            with self.subTest(case=case), self.assertRaises(ValueError):
                check_bundle(self.spec, self.approval, docs, **(self.options | {"evidence": pins}))

    def test_duplicate_ids_and_payload_paths(self):
        for key, group, field, value in (("intent-ledger", "brief_clauses", "evidence", "different"),
                                         ("candidate-manifest", "artifacts", "sha256", "0"*64)):
            docs = deepcopy(self.docs)
            rows = docs[key][group]
            rows.append(rows[0] | {field: value})
            pins = bind(docs, self.approval)
            with self.assertRaises(ValueError):
                check_bundle(self.spec, self.approval, docs, **(self.options | {"evidence": pins}))

    def test_file_evidence(self):
        original = self.root/"artifacts"/"map.pdf"
        original.write_bytes(b"different")
        with self.assertRaises(ValueError):
            check_bundle(self.spec, self.approval, self.docs, **self.options)
        original.rename(self.root/"outside")
        (self.root/"outside").write_bytes(b"S9 synthetic bytes")
        original.symlink_to(self.root/"outside")
        with self.assertRaises(ValueError):
            check_bundle(self.spec, self.approval, self.docs, **self.options)

    def test_nonfinite(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.assertRaises(ValueError):
                validate("v0.3/design-plan", self.docs["design-plan"] | {"scale": value})
