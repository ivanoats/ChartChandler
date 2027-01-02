"""Project the shared guide plan into the two independent local media."""
import json
from importlib.metadata import version
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
import tempfile

from ..contracts import ROOT, require_web_workspace, canonical, save
from ..runner import wait_process
from .batch import renderer, run_batch


def web_guide(guide, output):
    template = (ROOT/"apps/map-export/guide.html").read_text()
    scale_slot = "  /*__PROFILE_SCALE__*/\n"
    if template.count("__GUIDE_JSON__") != 1 or template.count(scale_slot) != 1:
        raise ValueError("Invalid guide template")
    profile_scale = ""
    if guide.get("edition") == 2:
        profile_scale = "  describeScale();\n"
        assets = ROOT/"apps/map-export"
        names = canonical(json.loads((output/"screen.json").read_bytes())).decode().replace("<",r"\u003c")
        overlay = (assets/"guide-labels.js").read_text().replace("__SCREEN_LABELS__",names)
        template = (template.replace("</style>",(assets/"guide-labels.css").read_text()+"</style>")
                    .replace('src="full.png"', 'src="context.png"')
                    .replace("Keep full.png", "Keep the companion PNGs")
                    .replace("new ResizeObserver(", overlay+"\nnew ResizeObserver(")
                    .replace("  pin();", "  pin();\n  labelMap();"))
    data = canonical(guide).decode().replace("<", r"\u003c")
    template = template.replace(scale_slot, profile_scale)
    (output/"index.html").write_text(template.replace("__GUIDE_JSON__", data))


def render_guide(spec, guide, source, output):
    if spec.get("medium") == "web":
        require_web_workspace()
    executable = renderer("plates")
    with tempfile.TemporaryDirectory(dir=output.parent) as home:
        directory = Path(home).resolve()
        inputs = ["larchwater.gpkg", "elevation.tif", "background.png"]
        for file in inputs:
            copyfile(source/file, directory/file)
        layout = {k: guide[k] for k in ("title", "frames", "frame_in", "scale")}
        layout.update(medium=spec["medium"], edition=guide.get("edition", 1),
                      stops=[{k: stop[k] for k in ("x", "y", "name")} for stop in guide["stops"]])
        files = ["full.png", "labels.json"]
        if layout["edition"] == 2:
            layout.update(continuation_y_pt=guide["continuation_y_pt"], landmarks_km=guide["landmarks_km"])
            files.extend(["context.png", "locator.png", "screen.json"])
        if spec["medium"] == "print":
            files.extend(["west.png", "east.png", "overview.png", "cover.png", "guide.qgz",
                          "full.pgw", "larchwater.gpkg", "elevation.tif"])
        job = dict(operation="plates", crs=spec["geography"]["crs"], inputs=inputs, layout=layout)
        work, versions = run_batch(executable, directory, job, files, wait_process=wait_process)
        save(output/"guide.json", guide)
        for file in files:
            (work/file).rename(output/file)
        if spec["medium"] == "print":
            # PDF compression can hold Python's GIL beyond the lease heartbeat.
            # Keep queue ownership and cancellation in the parent during composition.
            command = [sys.executable, "-I", "-m", "chart_chandler.renderers.print.guidebook"]
            if "typefaces" in versions:
                command.append(versions["typefaces"])
            with subprocess.Popen(command, cwd=output, stdin=subprocess.DEVNULL) as proc:
                if wait_process(proc):
                    raise RuntimeError("Guide composition failed")
            versions.update({key: version(key) for key in ("reportlab", "pypdfium2", "pypdf")})
        else:
            web_guide(guide,output)
        return dict(versions, guide=spec["style"]["profile_id"], pillow=version("pillow"), shapely=version("shapely"))
