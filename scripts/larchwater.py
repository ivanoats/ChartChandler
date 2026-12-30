"""Build a local study and attach the standalone web viewer to its GIS proofs."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import tempfile

from chart_chandler.renderers.batch import renderer, run_batch


if __name__ == "__main__":
    executable = renderer("study")
    root = Path(__file__).resolve().parents[1]
    parent = root / "runs"
    parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as profile:
        home = Path(profile)
        work, _ = run_batch(executable, home, dict(operation="study", inputs=[]),
                            ["Larchwater.pdf", "Larchwater.qgz", "manifest.json", "labels.json",
                             "elevation.tif", "larchwater.gpkg", "survey.png", "atlas.png", "night.png"],
                            timeout=240)
        manifest = json.loads((work/"manifest.json").read_bytes())
        viewer = work / "study.html"
        copyfile(root/"apps/map-export/study.html", viewer)
        manifest["sha256"]["study.html"] = sha256(viewer.read_bytes()).hexdigest()
        (work/"manifest.json").write_text(json.dumps(manifest, indent=2))
        output = parent / ("larchwater-" + home.name[3:])
        work.rename(output)
        print(output)
