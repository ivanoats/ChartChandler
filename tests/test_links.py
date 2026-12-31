"""The Markdown link check reports what a fresh clone cannot open."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.check_links import problems

ROOT = Path(__file__).resolve().parents[1]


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

    def test_checks_reference_definitions(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        (root/"guide.md").write_text("# Guide\n")
        (root/"README.md").write_text(
            "[a][ok] [b][proof] [c][gone] [d][web] note[^1]\n\n[ok]: guide.md#guide \"Guide\"\n"
            "[proof]: runs/proof.html\n[gone]: <guide.md#missing>\n[web]: https://example.invalid/x\n[^1]: Plain words.\n")
        self.assertEqual(list(problems(root, ["README.md", "guide.md"])), [
            "README.md:4: runs/proof.html is not in the repository",
            "README.md:5: guide.md#missing has no such heading"])

    def test_links_stay_inside_the_repository(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        (root/"docs").mkdir()
        (root/"docs/guide.md").write_text("[root](../) [here](./)\n")
        (root/"README.md").write_text("[bad](../)\n")
        self.assertEqual(list(problems(root, ["README.md", "docs/guide.md"])),
                         ["README.md:1: ../ is not in the repository"])


class TrialImportTests(TestCase):
    def test_trials_load_as_modules_and_as_files(self):
        for name in ("brief_trials", "review_trials"):
            for code in (f"import scripts.{name}", f"import runpy; runpy.run_path('scripts/{name}.py')"):
                path = ["scripts"] if "runpy" in code else []
                with self.subTest(code=code):
                    run = subprocess.run([sys.executable, "-c", f"import sys; sys.path[:0] = {path}; {code}"],
                                         cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, run.stderr)
