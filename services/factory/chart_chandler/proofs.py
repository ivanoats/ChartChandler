"""Materialize a candidate review copy or an explicitly reviewed local benchmark."""
import hashlib
import json
from pathlib import Path
import re
import tempfile
from uuid import uuid4

from .contracts import require_web_workspace, save, validate
from .workflow import hashes


def _copy_proofs(root, entry, dest):
    job, key = entry["id"], entry["render_key"]
    if not re.fullmatch("[a-f0-9]{32}", job) or not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid render reference")
    source = root / job / "attempts" / key / "artifacts"
    files = {**entry["artifacts"], "run.json":entry["run_sha256"]}
    if hashes(source) != files:
        raise ValueError("Candidate changed during review")
    for name, expected in files.items():
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Invalid candidate path")
        blob = (source / path).read_bytes()
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError("Unverified candidate")
        target = dest / path
        target.parent.mkdir(exist_ok=True, parents=True)
        with target.open("xb") as stream:
            stream.write(blob)


def prepare(runs: Path, printed: Path, web: Path, decision: Path | None = None):
    require_web_workspace()
    from .evaluate.review import template_with_report, assess

    roots = {"print":printed,"web":web}
    if decision is None:
        form, report = template_with_report(printed, web)
        label = "candidate"
    else:
        form = json.loads(decision.read_bytes())
        report = assess(printed, web, form)
        label = "reviewed"
    validate("qa-report", report)
    if any(c["verdict"] != "pass" for c in report["checks"] if c["id"] != "VIS-01"):
        raise ValueError("Blocking evidence missing or changed")
    if decision is not None and (not report["accepted"] or
            {c["id"]:c["verdict"] for c in report["checks"]} !=
            {k:"pass" for k in ("VIS-01","RUN-01","GEO-02","GEO-03")}):
        raise ValueError("Owner review incomplete or rejected")
    if runs.is_symlink():
        raise ValueError("Unsafe output root")
    runs.mkdir(exist_ok=True, parents=True)
    target = runs / (label + "-" + uuid4().hex[:10])
    with tempfile.TemporaryDirectory(dir=runs) as staging:
        bundle = Path(staging) / label
        bundle.mkdir()
        for medium, root in roots.items():
            _recovered, baseline = [job for job in form["jobs"] if job["medium"] == medium]
            _copy_proofs(root, baseline, bundle / medium)
        if any("pending" in job for job in form["jobs"]):
            from .records import copy_pending
            if decision is not None:
                raise ValueError("Worker evidence is diagnostic only")
            records = bundle / "records"
            records.mkdir()
            for job in form["jobs"]:
                copy_pending(roots[job["medium"]], job, records/job["id"])
        for name, item in (("review", form), ("evidence", report)):
            (bundle / f"{name}.json").write_text(json.dumps(item, indent=2, ensure_ascii=False) + "\n")
        if decision is None:
            html = Path(__file__).with_name("review.html").read_text()
            payload = json.dumps(form).replace("<", "\\u003c")
            (bundle / "review.html").write_text(html.replace("__REVIEW_BINDING__", payload))
        save(bundle / "manifest.json", {"status":label,"sha256":hashes(bundle)})
        bundle.rename(target)
    return {"path":str(target), "status":label, "accepted":report["accepted"]}
