"""Build a portable local review from independently verified atlas worker jobs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from chart_chandler.contracts import ROOT, canonical, save
from chart_chandler.design.registry import briefs
from chart_chandler.evaluate.briefs import verify_group
from chart_chandler.evaluate import local
from chart_chandler.workflow import hashes


def copy_stage(source, dest):
    """Copy only the verified checkpoint inventory. Never copy the operator ledgers."""
    manifest = json.loads(local(source.parent, "manifest.json").read_bytes())
    if hashes(source) != manifest["files"]:
        raise ValueError("Unstable checkpoint")
    for name, expected in manifest["files"].items():
        path = source/name
        blob = local(path.parent, path.name).read_bytes()
        if sha256(blob).hexdigest() != expected:
            raise ValueError("Changed file during proof assembly")
        target = dest/name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(blob)


def review(root):
    jobs = json.loads(local(root, "jobs.json").read_bytes())
    verified = verify_group(root, jobs)
    out = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="reading-room-"))
    cases = {}
    targets = {b["id"]: b["sheet"] for b in briefs()}
    for row in jobs:
        key, job, medium = row["case"], row["job"], row["medium"]
        stages = verified[job]
        mode = "resumed" if row["interrupted"] else "clean"
        record = out/key/medium/mode
        for stage in ("selection", "candidate", "evidence", "evaluate"):
            copy_stage(stages[stage], record)
        report = json.loads((record/"qa-report.json").read_bytes())
        case = cases.setdefault(key, {"key": key, "jobs": []})
        case["jobs"].append(dict(**row, candidate=report["candidate_hash"],
                                qa=sha256(canonical(report)).hexdigest()))
        if row["interrupted"]:
            # Repeated payloads are identical. Keep the second render's own metadata.
            (record/"run.json").write_bytes(local(stages["render"], "run.json").read_bytes())
            continue
        product = out/key/medium
        copy_stage(stages["render"], product)
        if medium == "print":
            spec = json.loads(local(root/job, "spec.json").read_bytes())
            atlas = json.loads((product/"atlas.json").read_bytes())
            names = {f["id"]:f["name"] for f in atlas["features"] if f["kind"] == "stop"}
            focus = targets[key] if len(atlas["pages"]) > 1 else None
            if focus and not 1 <= focus <= len(atlas["pages"]):
                raise ValueError("Reading task points outside the selected series")
            case.update(title=spec["title"], purpose=spec["purpose"], audience=spec["audience"], focus=focus,
                        rationale=spec["medium_rationale"], profile=spec["style"]["profile_id"],
                        family=atlas["family"], task=key.rsplit("-",1)[1], scale=atlas["pages"][0]["scale"],
                        pages=[[names[k] for k in p["stops"]] for p in atlas["pages"]],
                        trim=[spec["print"][k] for k in ("trim_width_in", "trim_height_in")])
    data = dict(accepted=False, status="awaiting-review", cases=list(cases.values()))
    save(out/"comparison.json", data)
    html = (ROOT/"apps/map-export/briefs.html").read_text()
    (out/"index.html").write_text(html.replace("__CASES__", canonical(data["cases"]).decode().replace("<", r"\u003c")))
    save(out/"manifest.json", dict(accepted=False, sha256=hashes(out)))
    archive = out.with_suffix(".zip")
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as z:
        for path in sorted(out.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(out))
    with ZipFile(archive) as z:
        if {name: sha256(z.read(name)).hexdigest() for name in z.namelist()} != hashes(out):
            raise ValueError("Archive verification failed")
    print(out, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    review(parser.parse_args().directory)
