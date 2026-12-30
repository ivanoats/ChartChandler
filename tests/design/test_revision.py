"""A new edition must pass through intake, source policy and design independently."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from chart_chandler.contracts import ROOT
from chart_chandler.data import snapshot
from chart_chandler.workflow import source, design


class RevisionTests(unittest.TestCase):
    def test_revised_draft_cannot_reuse_old_identity(self):
        for medium in ("print","web"):
            old,new = [json.loads((ROOT/f"examples/{stem}-{medium}.json").read_bytes())
                       for stem in ("larchwater", "larchwater-2")]
            self.assertEqual(snapshot(old), snapshot(new))
            for field in ("id","style"):
                with self.assertRaises(ValueError):
                    snapshot(dict(old, **{field:new[field]}))

    def test_edition_changes_labels_not_elevation_profile(self):
        with TemporaryDirectory() as folder:
            data = Path(folder)
            plans = []
            for n,stem in enumerate(("larchwater-print","larchwater-2-print","larchwater-2-web")):
                spec = json.loads((ROOT/f"examples/{stem}.json").read_bytes())
                if n==0:
                    source(spec,{},data)
                out=data/stem
                out.mkdir()
                design(spec,dict(source=data),out)
                plans.append(json.loads((out/"guide.json").read_bytes()))
            before,after,web=plans
            self.assertEqual(after,web)
            self.assertNotEqual(before["stops"][0]["note"],after["stops"][0]["note"])
            self.assertEqual(after["edition"],2)
            self.assertNotIn("edition",before)
            self.assertEqual(before["profile"],after["profile"])
            self.assertIn("490 m",after["feature_text"])
            self.assertTrue(after["feature_text"].startswith(after["profile_note"]))
            self.assertIn("490 m in 1.4 km",after["profile_note"])
