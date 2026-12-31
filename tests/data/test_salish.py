"""Fail closed on invalid inputs, even before drafting an orientation map."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler.contracts import digest_bytes
from chart_chandler.data import salish
from scripts import import_salish


class SanJuanInputs(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.metadata = salish.load()

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.public = self.root / "fixtures/public"
        self.public.mkdir(parents=True)
        self.data = self.public / "san-juan.geojson"
        self.record = self.public / "san-juan.provenance.json"
        self.data.write_bytes(self.raw)
        self.record.write_bytes(self.metadata)

    def test_archive_refusal_precedes_gdal(self):
        with patch.object(import_salish.subprocess, "run", side_effect=AssertionError("called GDAL")):
            for content in (b"wrong archive", bytes(2_000_001)):
                self.data.write_bytes(content)
                with self.assertRaises(ValueError):
                    import_salish.prepare(self.data, self.record)

    def test_two_separate_digest_checks_precede_parsing(self):
        self.assertEqual(salish.load(self.root), (self.raw, self.metadata))
        meta = json.loads(self.metadata)
        self.assertEqual(meta["data_sha256"], digest_bytes(self.raw))
        self.assertEqual([a["sha256"] for a in meta["archives"]], [import_salish.EDGES, import_salish.WATER])
        for path in (self.data, self.record):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with patch.object(json, "loads", side_effect=AssertionError("parsed unverified file")):
                with self.assertRaisesRegex(ValueError, "digest"):
                    salish.load(self.root)
            path.write_bytes(original)

    def test_unknown_rights_fail_even_with_a_matching_metadata_pin(self):
        changed = json.dumps(json.loads(self.metadata) | {"license": "unknown"}).encode()
        self.record.write_bytes(changed)
        with patch.object(salish, "PROVENANCE_SHA256", digest_bytes(changed)):
            with self.assertRaisesRegex(ValueError, "provenance"):
                salish.load(self.root)

    def test_bounds_and_link_refusal(self):
        self.data.write_bytes(bytes(512 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "oversized"):
            salish.load(self.root)
        self.data.write_bytes(self.raw)
        target = self.data.rename(self.root / "other")
        self.data.symlink_to(target)
        with self.assertRaises(ValueError):
            salish.load(self.root)
        self.data.unlink()
        self.data.hardlink_to(target)
        with self.assertRaises(ValueError):
            salish.load(self.root)
        target.unlink()
        self.assertEqual(salish.load(self.root)[0], self.raw)
        folder = self.public.rename(self.root / "renamed")
        self.public.symlink_to(folder)
        with self.assertRaises(ValueError):
            salish.load(self.root)

    def test_malformed_geography_and_crs_are_rejected(self):
        for index, change in (
            (0, {"coordinates": [[[[-123, 48.55], [-123, 48.56], [-122.99, 48.55]]]]}),
            (0, {"coordinates": [[[[-123, 48.55], [-122.99, 48.56], [-123, 48.56],
                                   [-122.99, 48.55], [-123, 48.55]]]]}),
            (1, {"coordinates": [[]]}),
            (2, {"crs": "EPSG:26910"}),
            (2, {"coordinates": [500000, 5400000]}),
            (2, {"coordinates": [48.536102, -123.014296]}),
            (2, {"coordinates": [-123.014296, 48.536102, 10]}),
            (2, {"coordinates": [-123.014296, 48.536103]}),
        ):
            collection = json.loads(self.raw)
            collection["features"][index]["geometry"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                salish.validate_collection(collection)
        with self.assertRaises(ValueError):
            salish.validate_collection(json.loads(self.raw) | {"crs": "EPSG:4326"})

    def test_unknown_or_unsupported_labels_never_fall_back(self):
        for label in (None, "", "  ", "オーカス", "Orcas\u202e", "<script>", "Wrong"):
            collection = json.loads(self.raw)
            props = collection["features"][3]["properties"]
            if label is None:
                del props["name"]
            else:
                props["name"] = label
            with self.subTest(label=label), self.assertRaises(ValueError):
                salish.validate_collection(collection)
