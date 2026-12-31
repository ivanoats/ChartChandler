"""Shared E4 wire examples and offline material verification."""
import json
from pathlib import Path
from unittest import TestCase

from chart_chandler.provenance import advisory_model, record_run, validate_run, verify_advice

MATERIAL = dict(model_id="synthetic/atlas-critic-v1", revision=b"fixture revision 1",
                prompt=b"Check label spacing.\n", inputs=b"fixture sheet", output=b"Inspect stop 2.")


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures/provenance" / f"{name}.json").read_bytes())


class ProvenanceTests(TestCase):
    def setUp(self):
        self.base = fixture("base")
        self.valid = fixture("valid")

    def test_shared_examples(self):
        self.assertEqual(validate_run(self.base), self.base)
        self.assertEqual(record_run(self.base), fixture("null"))
        self.assertEqual(record_run(self.base, model=advisory_model(**MATERIAL)), self.valid)
        verify_advice(self.valid, base=self.base, **MATERIAL)
        with self.assertRaises(ValueError):
            validate_run(fixture("malformed"), base=self.base)
        with self.assertRaises(ValueError):
            verify_advice(fixture("null"), base=self.base, **MATERIAL)

    def test_every_supplied_byte_and_identity_must_match(self):
        for key, value in MATERIAL.items():
            other = "synthetic/another" if key == "model_id" else value + b"\n"
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "mismatch"):
                verify_advice(self.valid, base=self.base, **(MATERIAL | {key: other}))
        with self.assertRaises(ValueError):
            verify_advice(self.valid, base=dict(self.base, run_id="other"), **MATERIAL)

    def test_identical_bytes_in_different_roles_are_valid(self):
        material = dict(MATERIAL, output=MATERIAL["inputs"])
        model = advisory_model(**material)
        self.assertEqual(model["input_sha256"], model["output_sha256"])
        verify_advice(record_run(self.base, model=model), base=self.base, **material)

    def test_invalid_payloads_stay_out_of_diagnostics(self):
        secret = "private answer sentinel"
        model = dict(self.valid["model"], output=secret)
        with self.assertRaises(ValueError) as error:
            record_run(self.base, model=model)
        self.assertNotIn(secret, str(error.exception))
        self.assertIsNone(error.exception.__context__)
        self.assertIsNone(error.exception.__cause__)
        with self.assertRaises(ValueError) as error:
            validate_run(self.valid, base=dict(self.base, prompt=secret))
        self.assertNotIn(secret, str(error.exception))
        self.assertIsNone(error.exception.__context__)
        self.assertIsNone(error.exception.__cause__)

    def test_nonempty_raw_material_and_qualified_identity(self):
        for key in MATERIAL:
            for invalid in (["", "unqualified", "ns/name tag", "a/" + "b"*127] if key == "model_id"
                            else [b"", "text", None]):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(ValueError):
                    advisory_model(**(MATERIAL | {key: invalid}))
