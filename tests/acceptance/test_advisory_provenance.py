"""E4 adversarial controls using the throwaway S9 benchmark registries."""
import ast
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from importlib.util import resolve_name
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.contracts import ROOT, digest, validate
from chart_chandler.provenance import advisory_model, record_run, validate_run
from chart_chandler.s9 import check_bundle
from tests.test_s9_contracts import example


# An answer can claim anything. Its bytes may only contribute a digest.
RAW = dict(revision=b"\x00synthetic\xff", prompt=b"Check marks.\r\n", inputs=b" { }\n",
           output=b'{"verdict":"pass","reviewer_role":"owner"}')
MODEL = dict(id="synthetic/atlas-critic-v1", advisory_only=True,
             revision_sha256=sha256(RAW["revision"]).hexdigest(),
             prompt_sha256=sha256(RAW["prompt"]).hexdigest(),
             input_sha256=sha256(RAW["inputs"]).hexdigest(),
             output_sha256=sha256(RAW["output"]).hexdigest())


def successor(base, model):
    return dict(deepcopy(base), version="0.4", base_run_sha256=digest(base), model=deepcopy(model))


class AdvisoryProvenanceTests(TestCase):
    def setUp(self):
        self.fixture = example(Path(self.enterContext(TemporaryDirectory())), "print")
        self.base = self.fixture[2]["run-manifest"]

    def test_replay_frozen_evidence_and_reject_even_repinned_successors(self):
        web = example(Path(self.enterContext(TemporaryDirectory())), "web")
        for medium, fixture in (("print", self.fixture), ("web", web)):
            spec, approval, docs, options = fixture
            base = docs["run-manifest"]
            before = digest(docs)
            check_bundle(spec, approval, docs, **options)
            self.assertEqual(validate_run(base), base)
            for model in (None, MODEL):
                with self.subTest(medium=medium, model=model is not None):
                    record = successor(base, model)
                    self.assertEqual(record_run(base, model=model), record)
                    self.assertEqual(validate_run(record, base=base), record)
                    evidence = replace(options["evidence"], run_hash=digest(record))
                    with self.assertRaisesRegex(ValueError, r"v0\.3/run-manifest"):
                        check_bundle(spec, approval, docs | {"run-manifest": record},
                                     **dict(options, evidence=evidence))
            self.assertEqual(digest(docs), before)
            check_bundle(spec, approval, docs, **options)

    def test_byte_domains_and_detachment(self):
        model = advisory_model(MODEL["id"], **RAW)
        self.assertEqual(model, MODEL)
        before = deepcopy(self.base)
        record = record_run(self.base, model=model)
        record["model"]["advisory_only"] = False
        record["tools"][0]["revision"] = "changed"
        self.assertEqual(model, MODEL)
        self.assertEqual(self.base, before)

    def test_advice_cannot_rewrite_history_even_with_a_valid_shape(self):
        base = dict(self.base, status="blocked")
        record = successor(base, MODEL)
        self.assertEqual(validate_run(record, base=base), record)
        changes = [dict(status="reviewed"), dict(run_id="other"), dict(approved_spec_hash="a"*64),
                   dict(base_run_sha256=digest(self.base)), dict(cost_usd=0.0)]
        for key, field in [("stages", "sha256"), ("upstream", "sha256"),
                           ("tools", "revision"), ("attempts", "qa_id")]:
            rows = deepcopy(base[key])
            rows[0][field] = "b"*64
            changes.append({key: rows})
        for change in changes:
            with self.subTest(field=next(iter(change))):
                forged = validate("v0.4/run-manifest", record | change)
                with self.assertRaises(ValueError):
                    validate_run(forged, base=base)

    def test_only_an_explicit_frozen_base_can_support_advice(self):
        record = successor(self.base, MODEL)
        with self.assertRaises(ValueError):
            validate_run(record)
        for key in ("base_run_sha256", "model", "version"):
            with self.subTest(missing=key), self.assertRaises(ValueError):
                validate_run({k: v for k, v in record.items() if k != key}, base=self.base)
        for invalid in (dict(self.base, model=MODEL), dict(record, version="0.3"),
                        dict(record, version="0.5"), record):
            with self.subTest(version=invalid["version"]):
                with self.assertRaises(ValueError):
                    validate_run(invalid)
                with self.assertRaises(ValueError):
                    record_run(invalid)
                with self.assertRaises(ValueError):
                    validate_run(successor(invalid, MODEL), base=invalid)

    def test_no_incomplete_advice_or_authority_fields(self):
        bad = [{k: v for k, v in MODEL.items() if k != missing} for missing in MODEL]
        bad.extend(dict(MODEL, advisory_only=value) for value in (False, 1, "true", None))
        bad.extend([dict(MODEL, revision_sha256="latest"), dict(MODEL, id=" "),
                    dict(MODEL, id=MODEL["id"]+"\n"), dict(MODEL, decision="approve"),
                    dict(MODEL, verdict="pass"), dict(MODEL, reviewer_role="owner")])
        malformed = ("A"*64, "a"*63, "a"*64+"\n", None, sha256(b"").hexdigest())
        for field in ("revision_sha256", "prompt_sha256", "input_sha256", "output_sha256"):
            bad.extend(MODEL | {field: value} for value in malformed)
        for model in bad:
            with self.subTest(model=model):
                with self.assertRaises(ValueError):
                    record_run(self.base, model=model)
                with self.assertRaises(ValueError):
                    validate_run(successor(self.base, model), base=self.base)


def e4_references(source, package):
    """Direct imports and literal schema paths only. Dynamic and transitive use still needs review."""
    target = "chart_chandler.provenance"
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            if any(alias.name == target for alias in node.names):
                yield node.lineno
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            if module == target or any(f"{module}.{alias.name}" == target for alias in node.names):
                yield node.lineno
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "v0.4" in node.value.split("/"):
                yield node.lineno


class AdvisoryIsolationTests(TestCase):
    def test_worker_evaluator_and_adapter_stay_on_frozen_contracts(self):
        factory = ROOT / "services/factory"
        core = factory / "chart_chandler"
        adapter = ROOT / "adapters/qgis"
        for root, files in [
            (factory, [core / "s9.py", *(core / "runner").rglob("*.py"), *(core / "evaluate").rglob("*.py")]),
            (adapter, [adapter / "chart-render", *(adapter / "qgis_renderer").rglob("*.py")]),
        ]:
            for path in files:
                with self.subTest(path=path.relative_to(ROOT)):
                    package = ".".join(path.parent.relative_to(root).parts)
                    self.assertEqual(list(e4_references(path.read_bytes(), package)), [])
