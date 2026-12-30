"""Local synthetic guide proofs only. Each job uses the real factory and an isolated test ledger."""
from pathlib import Path
import argparse
import json
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from benchmark import benchmark
from chart_chandler.contracts import ROOT, save
from chart_chandler.workflow import Factory, hashes


def proof(folder, results):
    from chart_chandler.evaluate.guide_pair import compare_guides
    evidence = compare_guides(folder, results)
    jobs = Factory(folder).jobs
    review = folder / "proof"
    review.mkdir()
    for medium, records in results.items():
        job = records[-1]["id"]
        output = review / medium
        output.mkdir()
        run = json.loads(jobs.artifact(job, "render", "run.json"))
        for name in [*run["sha256"], "run.json"]:
            if Path(name).name != name:
                raise ValueError("Expected flat guide output")
            (output/name).write_bytes(jobs.artifact(job, "render", name))
        for stage, name in [("source","sources.json"),("design","design.json"),("evaluate","evaluation.json")]:
            (review/f"{medium}-{name}").write_bytes(jobs.artifact(job, stage, name))
        (review/f"{medium}-spec.json").write_bytes((folder/job/"spec.json").read_bytes())
    save(review/"comparison.json", evidence)
    save(review/"manifest.json", dict(accepted=False, purpose="Local inspection only", sha256=hashes(review)))
    with ZipFile(folder/"Larchwater-guide.zip","x",compression=ZIP_DEFLATED,compresslevel=1) as archive:
        for path in sorted(review.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(review))
    from chart_chandler.renderers.print.guide_preview import previews
    previews(folder)
    print(review,flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--edition", type=int, choices=[1,2], default=1)
    prefix = "larchwater-2-" if parser.parse_args().edition == 2 else "larchwater-"
    (ROOT/"runs").mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="guide-", dir=ROOT/"runs"))
    print(folder,flush=True)
    results = {"print":[], "web":[]}
    for medium, records in results.items():
        for fault in (True,False):
            row = benchmark(folder,prefix+medium,fault)
            records.append(row)
            save(folder/"results.json",results)
            expected = {"RUN-01","VIS-01"} | ({"GEO-03"} if medium=="web" else set())
            if any(status != ("unverified" if key in expected else "pass") for key,status in row["checks"].items()):
                raise RuntimeError("Unexpected check. Inspect the evaluation before comparing outputs.")
    proof(folder,results)
