"""The Markdown link check reports what a fresh clone cannot open."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.check_links import problems


class LinkTests(TestCase):
    def test_reports_untracked_files_and_missing_headings(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        (root/"docs").mkdir()
        (root/"runs").mkdir()
        (root/"runs/proof.html").write_text("local only")
        (root/"docs/guide.md").write_text("# Guide\n\n## Review and repair · 2026\n\n## Again\n\n## Again\n")
        good = ("[a](docs/guide.md) [b](docs/guide.md#review-and-repair--2026) [c](docs/guide.md#again-1) "
                "[d](https://example.invalid/x) [e](docs/) `[f](missing.md)`\n\n```\n[g](missing.md)\n```\n")
        (root/"README.md").write_text(good)
        tracked = ["README.md", "docs/guide.md"]
        self.assertEqual(list(problems(root, tracked)), [])
        (root/"README.md").write_text(good + "[h](runs/proof.html)\n[i](docs/guide.md#missing)\n[j](missing.md)\n")
        self.assertEqual([p.split(": ", 1)[1] for p in problems(root, tracked)], [
            "runs/proof.html is not in the repository", "docs/guide.md#missing has no such heading",
            "missing.md is not in the repository"])
