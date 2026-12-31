"""Browser checks need the local acceptance scripts and their workspace dependencies."""
from unittest import TestCase
from unittest.mock import patch

from chart_chandler import evaluate
from chart_chandler.evaluate import atlas, guide


class WebWorkspace(TestCase):
    @patch("chart_chandler.workspace.INSTALLED", True)
    def test_installed_evaluators_fail_before_examining_web_artifacts(self):
        web = {"medium": "web"}
        for check, args in (
            (evaluate.evaluate, (web, None, None)),
            (guide.inspect_guide, (web, None, None)),
            (atlas.inspect_atlas, (web, None, None)),
            (evaluate.browser, (None,)),
            (guide.browser, (None,)),
            (atlas.web_sheets, (web, None, 2)),
        ):
            with self.subTest(check=check), self.assertRaisesRegex(ValueError, "source checkout"):
                check(*args)
