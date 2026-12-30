"""Read-only A6 ledger validation for a single synthetic atlas trial.

The worker has already evaluated the original PDF or browser output. Rebind all
observations to the same approved job. No operator decision is taken here.
"""
import json
from pathlib import Path
import re

from ..contracts import BASE_CHECKS, EXTRA_CHECKS, digest as canonical_hash, validate
from . import digest, local
from .atlas import TRIALS, controls, delivery, provenance, read, require, trial
from .benchmark import PENDING, _STAGES, _database, _events, _pending, _stage


def verify_job(root: Path, job: str) -> dict[str, Path]:
    root = Path(root)
    require(re.fullmatch("[0-9a-f]{32}", job), "Invalid job identifier")
    base = root / job
    attempts = base / "attempts"
    require(not root.is_symlink() and not base.is_symlink() and not attempts.is_symlink(), "Linked job")
    with _database(root, "jobs.sqlite3") as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        require(row and row["version"] == PENDING and row["state"] == "BLOCKED"
                and not row["lease"] and row["pending"] is None and json.loads(row["repairs"]) == {},
                "Expected completed, unaccepted trial")
        trace = [tuple(r) for r in db.execute("SELECT state,detail FROM events WHERE job=? ORDER BY id", (job,))]
    _events(trace, ("RENDERING", "recover") in trace, PENDING)
    spec = validate("mapspec", read(base, "spec.json"))
    approval = validate("approval", read(base, "approval.json"))
    brief = trial(spec)
    require(brief and spec["synthetic"] and spec["status"] == "draft"
            and approval["max_cost_usd"] == spec["limits"]["max_cost_usd"] == 0
            and digest(base/"spec.json") == row["spec_hash"] == approval["spec_sha256"]
            and digest(base/"approval.json") == row["approval_hash"], "Changed trial inputs")
    done = json.loads(row["done"])
    require(list(done) == list(_STAGES[PENDING]) and {p.name for p in attempts.iterdir()} ==
            {e["key"] for e in done.values()}, "Missing or extra checkpoints")
    stages = {key: _stage(base, key, row, entry) for key, entry in done.items()}
    source, design, render = (stages[k] for k in ("source", "design", "render"))
    run = read(render, "run.json")
    require(run["approval_sha256"] == row["approval_hash"]
            and run["source_sha256"] == approval["source_sha256"] == canonical_hash(read(source, "sources.json"))
            and run["design_sha256"] == canonical_hash(read(design, "design.json"))
            and digest(local(design, "atlas.json")) == digest(local(render, "atlas.json")),
            "Render differs from approved input or selected atlas")
    _pending(root, row, spec, approval, done, stages, run, atlas_trial=True)
    provenance(spec, render, source)
    delivery(spec, render)
    controls(spec, render, source)
    family, scale, _ = brief
    selected = read(stages["selection"], "design-plan.json")
    require(selected["layout"] == family and selected["scale"] == scale, "Unapproved scale or layout")
    original = read(stages["evaluate"], "evaluation.json")
    expected = BASE_CHECKS | EXTRA_CHECKS[spec["medium"]] | {"LBL-01"}
    require(set(spec["acceptance_checks"]) == expected and len(original["checks"]) == len(expected)
            and {c["id"]: c["verdict"] for c in original["checks"] if c["severity"] == "blocking"}
            == {key: "unverified" if key in {"RUN-01", "VIS-01"} else "pass" for key in expected},
            "Invalid or incomplete atlas QA")
    return stages


def verify_group(root: Path, jobs: list[dict]) -> dict[str, dict[str, Path]]:
    """Require exactly one clean and one interrupted execution per brief and medium."""
    root = Path(root)
    expected = {(case, medium, fault) for case in TRIALS for medium in ("web", "print") for fault in (True, False)}
    require(isinstance(jobs, list) and len(jobs) == len(expected), "Incomplete trial matrix")
    matrix = {}
    for item in jobs:
        require(isinstance(item, dict) and set(item) == {"case", "medium", "interrupted", "job"}
                and type(item["interrupted"]) is bool
                and all(isinstance(item[k], str) for k in ("job", "medium", "case"))
                and re.fullmatch("[0-9a-f]{32}", item["job"]), "Malformed trial declaration")
        slot = item["case"], item["medium"], item["interrupted"]
        require(slot in expected and slot not in matrix, "Unknown or repeated trial")
        matrix[slot] = item["job"]
    ids = set(matrix.values())
    require(len(ids) == len(expected), "Reused trial job")
    with _database(root, "jobs.sqlite3") as db:
        require({r[0] for r in db.execute("SELECT id FROM jobs")} == ids, "Wrong set of jobs")
        recovered = {r[0] for r in db.execute("SELECT job FROM events WHERE detail='recover'")}
        require(recovered == {job for (_, _, fault), job in matrix.items() if fault}, "Wrong recovery binding")
    checked, shared, repeats = {}, {}, {}
    for (case, medium, _), job in matrix.items():
        stages = verify_job(root, job)
        spec = read(root/job, "spec.json")
        require(spec["id"] == f"trial-{case}-{medium}" and spec["medium"] == medium, "Wrong task binding")
        run = read(stages["render"], "run.json")
        scope = {k: spec[k] for k in ("title", "purpose", "audience", "geography", "sources", "layers", "style")}
        common = (canonical_hash(scope), run["source_sha256"], digest(stages["render"]/"atlas.json"))
        require(shared.setdefault(case, common) == common, "Task, source or page plan differs across media")
        # delivery() has checked these file hashes against disk, including the PDF and every raster.
        products = {k: run[k] for k in ("spec_sha256", "design_sha256", "versions", "sha256")}
        require(repeats.setdefault((case, medium), products) == products, "Repeated outputs differ")
        checked[job] = stages
    return checked
