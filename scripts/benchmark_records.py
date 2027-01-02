"""Export original v0.3 records, or project verified legacy jobs into pending S9 evidence."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile

from chart_chandler.contracts import ROOT, digest, save, validate
from chart_chandler.records import candidate, copy_pending, select
from chart_chandler.evaluate.pending import pending_report
from chart_chandler.evaluate.review import template_with_report
from chart_chandler.s9 import check_pending
from chart_chandler.workflow import hashes


def database(root, file):
    path = root/file
    if path.is_symlink() or any(Path(str(path)+s).exists() for s in ("-journal", "-wal")):
        raise ValueError("Use a completed local benchmark")
    return closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True))


def load_job(root, binding):
    """Use only job identities and file hashes pinned by the verified ledger."""
    job = binding["id"]
    base = root/job
    spec = json.loads((base/"spec.json").read_bytes())
    approval = validate("approval", json.loads((base/"approval.json").read_bytes()))
    with database(root, "drafts.sqlite3") as db:
        row = db.execute("SELECT record FROM approvals WHERE id=?", (approval["id"],)).fetchone()
        draft = db.execute("SELECT spec_json,spec_sha256 FROM drafts WHERE id=?", (approval["draft_id"],)).fetchone()
        if (not row or json.loads(row[0]) != approval or not draft or json.loads(draft[0]) != spec
                or draft[1] != digest(spec) or approval["reviewer"] != "TEST DOUBLE · synthetic benchmark only"):
            raise ValueError("Only isolated synthetic benchmark decisions are eligible")
    with database(root, "jobs.sqlite3") as db:
        done = json.loads(db.execute("SELECT done FROM jobs WHERE id=?", (job,)).fetchone()[0])
    if done["render"]["key"] != binding["render_key"]:
        raise ValueError("Changed candidate checkpoint")
    qa = done["evaluate"]
    directory = base/"attempts"/qa["key"]
    manifest = (directory/"manifest.json").read_bytes()
    raw = (directory/"artifacts"/"evaluation.json").read_bytes()
    if (sha256(manifest).hexdigest() != qa["manifest"]
            or sha256(raw).hexdigest() != json.loads(manifest)["files"]["evaluation.json"]):
        raise ValueError("Changed evaluator checkpoint")
    return spec, approval, json.loads(raw), base/"attempts"/binding["render_key"]/"artifacts"


def project(root, binding, dest, stamp):
    if "pending" in binding:
        return copy_pending(root, binding, dest)
    spec, approval, original, art = load_job(root, binding)
    job, medium = binding["id"], spec["medium"]
    dest.mkdir()
    references = dest/"references"
    versions = json.loads((art/"run.json").read_bytes())["versions"]
    records = select(spec, approval, job, references, stamp, historical=True, typefaces=versions.get("typefaces"))
    if hashes(art) != binding["artifacts"] | {"run.json": binding["run_sha256"]}:
        raise ValueError("Benchmark files changed after verification")
    records["candidate-manifest"] = candidate(spec, approval, job, records, stamp, references=references,
                                               art=art, render_key=binding["render_key"])
    records["qa-report"] = pending_report(spec, records["candidate-manifest"], original, created_at=stamp)
    check_pending(spec, approval, records, original=original, root=ROOT, artifacts=art, references=references)
    for kind, record in records.items():
        save(dest/(kind+".json"), record)
    return dict(job=job, medium=medium, render_checkpoint=binding["render_manifest_sha256"],
                original_qa=digest(original), records={k:digest(v) for k,v in records.items()})


def export(print_root, web_root):
    roots = {"print": print_root.resolve(), "web": web_root.resolve()}
    form, report = template_with_report(roots["print"], roots["web"])
    jobs = form["jobs"]
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dest = Path(tempfile.mkdtemp(dir=ROOT/"runs", prefix="pending-"))
    rows = [project(roots[job["medium"]], job, dest/job["id"], stamp) for job in jobs]
    save(dest/"paired-evidence.json", report)
    origin = "worker" if "pending" in jobs[0] else "legacy-projection"
    save(dest/"manifest.json", dict(accepted=False, status="pending", origin=origin, jobs=rows, sha256=hashes(dest)))
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("print_root", type=Path)
    parser.add_argument("web_root", type=Path)
    args = parser.parse_args()
    print(export(args.print_root, args.web_root))
