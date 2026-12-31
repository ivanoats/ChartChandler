"""Pinned typefaces, and records made before they existed."""
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import atlas_records
from chart_chandler.data import snapshot
from chart_chandler.contracts import ROOT
from chart_chandler.design.briefs import draft
from chart_chandler.renderers import typefaces


class TypefaceTests(TestCase):
    def test_changed_file_is_refused(self):
        folder = Path(self.enterContext(TemporaryDirectory()))/"fonts"
        shutil.copytree(typefaces.FOLDER, folder)
        with patch.object(typefaces, "FOLDER", folder):
            for role, (name, _) in typefaces.FACES.items():
                typefaces.typeface(role)
                path = folder/(name+".ttf")
                path.write_bytes(path.read_bytes()+b"\0")
                with self.subTest(role=role), self.assertRaisesRegex(ValueError, "Changed typeface"):
                    typefaces.typeface(role)

    def test_both_media_record_the_same_label_bytes(self):
        name, digest = typefaces.FACES["Strong"]
        self.assertEqual(digest, sha256((typefaces.FOLDER/(name+".ttf")).read_bytes()).hexdigest())
        label = dict(id=name, revision="sha256:"+digest)
        for medium in ("print", "web"):
            self.assertIn(label, atlas_records.fonts(medium))

    def test_earlier_records_keep_their_system_typeface(self):
        old = dict(typography=dict(family="Arial Bold"))
        for profile, family in ((old, "Arial Bold"),
                                (dict(typography=dict(family=typefaces.LABEL)), typefaces.LABEL),
                                (dict(typography=dict(family="Comic Sans MS")), typefaces.LABEL)):
            self.assertEqual(atlas_records.label_font(profile), family)
        self.assertEqual([f["id"] for f in atlas_records.fonts("web", "Arial Bold")],
                         ["Arial", "Georgia", "Avenir-Next"])
        spec = draft("copper-vale-woodland", "web")
        source, raw = snapshot(spec, ROOT)
        current = atlas_records.fields(spec, source, raw)
        earlier = atlas_records.fields(spec, source, raw, label_font="Arial Bold")
        self.assertEqual(current["style-profile"]["typography"]["family"], "Liberation Sans Bold")
        current["style-profile"]["typography"]["family"] = "Arial Bold"
        self.assertEqual(current, earlier)
