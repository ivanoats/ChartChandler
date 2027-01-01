"""Keep the displaced Juniper Wash names under test without rendering the full matrix."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from chart_chandler.evaluate import atlas
from tests.acceptance.verify_network_matrix import JUNIPER, NetworkComparison, render


class JuniperLeaders(NetworkComparison, TestCase):
    def test_both_displaced_names_have_shorter_leaders(self):
        with TemporaryDirectory() as root:
            spec, art, source = render(Path(root), *JUNIPER)
            report = atlas.inspect_atlas(spec, art, source)
            self.assertFalse(report["accepted"])
            for check in report["checks"]:
                expected = "unverified" if check["id"] in {"VIS-01", "RUN-01"} else "pass"
                self.assertEqual(check["verdict"], expected, check)
            controls = atlas.controls(spec, art, source)
            sheets = atlas.layout(spec, art, 1)
            self.assertEqual(len(controls), 1)
            self.assertEqual(len(sheets), 1)
            self.check_sheet(JUNIPER, sheets[0], controls[0])
