"""Exercise the public file interface without QGIS or the GPL distribution."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from chart_chandler.renderers.batch import run_batch, typefaces
from chart_chandler.renderers.print import render


class BatchTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.program = self.work / "substitute"
        override = patch.dict(os.environ, CHART_CHANDLER_RENDERER=str(self.program))
        override.start()
        self.addCleanup(override.stop)

    def program_with(self, body):
        self.program.write_text(f"#!{sys.executable} -I\n" + body)
        self.program.chmod(0o700)

    def test_unavailable_or_incompatible_stops_before_render(self):
        root = Path(__file__).resolve().parents[3]
        spec = json.loads((root / "examples/synthetic-print.json").read_bytes())
        geometry = json.loads((root / "fixtures/synthetic-geometry.json").read_bytes())
        out = self.work / "output"
        out.mkdir()
        with self.assertRaises(FileNotFoundError):
            render(spec, geometry, out)
        self.program_with("""import sys
assert sys.argv[1:] == ["--capabilities"]
print('{"protocol":"map-batch-0","operations":["sheet"]}')
""")
        with self.assertRaisesRegex(ValueError, "map-batch-1"):
            render(spec, geometry, out)
        self.assertFalse(list(out.iterdir()))

    def test_declared_typefaces(self):
        self.assertIsNone(typefaces("sheet"))
        reply = '{"protocol":"map-batch-1","operations":["sheet"]%s}'
        self.program_with("print('%s')" % (reply % ""))
        self.assertIsNone(typefaces("sheet"))
        self.program_with("print('%s')" % (reply % ',"typefaces":"liberation-2.1.5"'))
        self.assertEqual(typefaces("sheet"), "liberation-2.1.5")
        with self.assertRaisesRegex(ValueError, "does not support"):
            typefaces("plates")

    def test_substitute_receives_only_public_render_inputs(self):
        self.program_with("""import json, sys
from pathlib import Path
if sys.argv[1:] == ["--capabilities"]:
    print('{"protocol":"map-batch-1","operations":["sheet"]}')
else:
    assert sys.argv[1:] == ["job.json"]
    request = json.loads(Path("job.json").read_bytes())
    assert set(request) == {"protocol", "operation", "sheet", "inputs", "crs", "title",
                            "palette", "extent", "scale", "layout"}
    assert request["protocol"] == "map-batch-1" and request["operation"] == "sheet"
    assert request["inputs"] == ["geometry.json"]
    assert json.loads(Path("geometry.json").read_bytes())["route"][0] == [100, 200]
    raise SystemExit(14)
""")
        root = Path(__file__).resolve().parents[3]
        out = self.work / "output"
        out.mkdir()
        with self.assertRaisesRegex(RuntimeError, "exited 14"):
            render(json.loads((root / "examples/synthetic-print.json").read_bytes()),
                   json.loads((root / "fixtures/synthetic-geometry.json").read_bytes()), out)
        self.assertFalse(list(out.iterdir()))

    def test_substitute_artifacts_and_unsafe_responses(self):
        self.program_with("""import json
from pathlib import Path
job = json.loads(Path("job.json").read_bytes())
folder = Path("artifacts")
folder.mkdir()
file = folder / "proof"
if job["case"] == "symlink":
    file.symlink_to("../job.json")
else:
    file.write_text("synthetic proof")
Path("result.json").write_text(json.dumps(dict(protocol="map-batch-1", operation="study",
    files=[] if job["case"] == "undeclared" else ["proof"], versions={"test": "1"})))
""")
        for case in ("valid", "symlink", "undeclared", "missing"):
            with self.subTest(case=case):
                folder = self.work / case
                folder.mkdir()
                job = dict(operation="study", case=case)
                if case == "valid":
                    artifacts, versions = run_batch(self.program, folder, job, ["proof"])
                    self.assertEqual((artifacts / "proof").read_text(), "synthetic proof")
                    self.assertEqual(versions, {"test": "1"})
                else:
                    with self.assertRaises(ValueError):
                        run_batch(self.program, folder, job, ["absent" if case == "missing" else "proof"])
