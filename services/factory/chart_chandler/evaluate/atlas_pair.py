"""Read-only A6 evidence for four quiescent synthetic atlas runs. Never grants acceptance."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from PIL import Image

from ..contracts import BASE_CHECKS, EXTRA_CHECKS, digest as canonical_hash, validate
from . import digest, local
from .atlas import controls, delivery, provenance, rasters, read, require
from .benchmark import _stage

PLACEMENTS = ("preferred", "alternates", "leaders")


def _open(root, name):
    path = local(root, name)
    require(not any(Path(str(path)+s).exists() for s in ("-journal", "-wal")), "Ledger in use")
    db = sqlite3.connect(path.absolute().as_uri()+"?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    return closing(db)


def _events(events, repairs, interrupted):
    expected = [("APPROVED", "queued")]
    for state in ("SOURCING", "DESIGNING"):
        expected.extend([(state, "start"), (state, "checkpoint")])
    for attempt in range(repairs+1):
        if attempt:
            expected.append(("RENDERING", "repair"))
        expected.append(("RENDERING", "start"))
        if interrupted and attempt == 1:
            expected.append(("RENDERING", "recover"))
        expected.extend([("RENDERING", "checkpoint"), ("EVALUATING", "start"), ("EVALUATING", "checkpoint")])
    expected.append(("BLOCKED", "independent checks incomplete or failed"))
    require(events == expected, "Unexpected trace or missing repair recovery")


def _report(report, required, final):
    validate("qa-report", report)
    checks = {c["id"]: c for c in report["checks"] if c["severity"] == "blocking"}
    require(not report["accepted"] and set(checks) == required and len(checks) == len(report["checks"]),
            "Unverified, duplicate or missing QA gate")
    for key, check in checks.items():
        expected = "unverified" if key in {"VIS-01", "RUN-01"} else "pass"
        if key == "LBL-01" and not final:
            expected = "fail"
        require(check["verdict"] == expected, f"Unexpected verdict for {key}")
    # Compare outcomes and defect evidence, ignoring browser timings.
    return {k: (v["verdict"], v["observation"] if k != "WEB-01" else None) for k, v in checks.items()}


def _job(root, db, drafts, job, medium, interrupted):
    row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
    base = root / job
    require(row and row["state"] == "BLOCKED" and row["pending"] is None and not row["lease"]
            and not base.is_symlink() and not (base/"attempts").is_symlink(), "Ineligible job")
    spec = validate("mapspec", read(base, "spec.json"))
    approval = validate("approval", read(base, "approval.json"))
    draft, = drafts.execute("SELECT * FROM drafts WHERE id=?", (approval["draft_id"],)).fetchall()
    record, = drafts.execute("SELECT record FROM approvals WHERE id=?", (approval["id"],)).fetchall()
    required = BASE_CHECKS | EXTRA_CHECKS[medium] | {"LBL-01"}
    require(spec["medium"] == medium and spec["status"] == "draft" and set(spec["acceptance_checks"]) == required
            and spec["limits"]["max_cost_usd"] == 0 and approval["reviewer"] == "TEST DOUBLE · synthetic atlas"
            and digest(base/"approval.json") == row["approval_hash"] == sha256(record[0]).hexdigest()
            and digest(base/"spec.json") == row["spec_hash"] == approval["spec_sha256"] == draft["spec_sha256"]
            and json.loads(draft["spec_json"]) == spec, "Changed draft or approval")
    repairs = json.loads(row["repairs"])
    count = repairs.get("render", 0)
    require(repairs == {"render": count} and 1 <= count <= min(2, spec["limits"]["max_repairs_per_stage"],
            spec["limits"]["max_repairs_total"]), "Unexpected repair count")
    events = db.execute("SELECT state,detail FROM events WHERE job=? ORDER BY id", (job,))
    _events([tuple(e) for e in events], count, interrupted)

    done = json.loads(row["done"])
    require(len(done) == 4+2*count and {p.name for p in (base/"attempts").iterdir()} ==
            {v["key"] for v in done.values()}, "Missing or extra attempts")
    history, inputs = [], {}

    def stage(name, suffix=""):
        entry = done[name+suffix]
        identity = [job, row["spec_hash"], row["approval_hash"], name, row["version"], inputs]
        if name == "render" and history:
            identity.append(history)
        require(entry["key"] == canonical_hash(identity), "Unbound stage or repair history")
        folder = _stage(base, name, row, entry)
        inputs[name] = entry["manifest"]
        return folder

    source, design = stage("source"), stage("design")
    sources = read(source, "sources.json")
    plan = validate("design-plan", read(design, "design.json"))
    atlas_hash = digest(local(design, "atlas.json"))
    require(plan["profile"] == spec["style"]["profile_id"] and plan["palette"] == spec["style"]["palette"]
            and not plan["omissions"], "Unexpected atlas treatment")
    records = []
    for i in range(count+1):
        final = i == count
        suffix = "" if final else f"-{i}"
        art, qa = stage("render", suffix), stage("evaluate", suffix)
        run = validate("run-manifest", read(art, "run.json"))
        provenance(spec, art, source)
        delivery(spec, art)
        require(run["approval_sha256"] == row["approval_hash"]
                and run["source_sha256"] == approval["source_sha256"] == canonical_hash(sources)
                and run["design_sha256"] == canonical_hash(plan)
                and run["sha256"]["atlas.json"] == atlas_hash
                and run["versions"]["placement"] == PLACEMENTS[i], "Changed inputs or placement")
        report = _report(read(qa, "evaluation.json"), required, final)
        records.append((run["versions"], report))
        if not final:
            decision = dict(round=i+1, overrides={"placement": PLACEMENTS[i+1]}, blocking=sorted(required),
                            failures=["LBL-01"], render_manifest=inputs.pop("render"),
                            evaluation_manifest=inputs.pop("evaluate"))
            require(done["evaluate"+suffix]["decision"] == decision, "Changed repair decision")
            history.append(decision)

    pages = len(controls(spec, art, source))
    if medium == "print":
        rasters(art, spec["print"], spec)
        output = []
        for n in range(1, pages+1):
            with Image.open(local(art, f"page-{n:02}.png")) as image:
                output.append(sha256(image.convert("RGB").tobytes()).hexdigest())
    else:
        output = digest(local(art, "index.html"))
    shared = {key: spec[key] for key in ("title", "purpose", "audience", "geography", "layers", "style", "sources")}
    return dict(spec=row["spec_hash"], approval=row["approval_hash"], design=canonical_hash(plan),
                records=records, output=output,
                common=dict(intent_sha256=canonical_hash(shared), source_sha256=sources["source"]["sha256"],
                            atlas_sha256=atlas_hash, pages=pages, placements=list(PLACEMENTS[:count+1]),
                            repairs_per_job=count))


def compare_pair(root: Path, jobs: dict[str, list[str]]) -> dict:
    """Expect [recovered, clean] IDs in each medium. Report supplemental evidence only."""
    require(set(jobs) == {"print", "web"} and all(isinstance(v, list) and len(v) == 2 for v in jobs.values()),
            "Expected one print and one web pair")
    ids = [job for pair in jobs.values() for job in pair]
    require(all(isinstance(j, str) and re.fullmatch("[0-9a-f]{32}", j) for j in ids) and len(set(ids)) == 4,
            "Invalid or duplicate job IDs")
    pairs = {}
    with _open(root, "jobs.sqlite3") as db, _open(root, "drafts.sqlite3") as drafts:
        for medium, pair in jobs.items():
            first, second = [_job(root, db, drafts, job, medium, i == 0) for i, job in enumerate(pair)]
            require(first == second, f"{medium} baseline differs from recovery")
            pairs[medium] = first
    require(pairs["print"]["common"] == pairs["web"]["common"], "Sibling atlases differ")
    return dict(accepted=False, jobs=jobs, recoveries=2, print_pixels_sha256=pairs["print"]["output"],
                web_sha256=pairs["web"]["output"], checks={"RUN-01":"pass", "VIS-01":"unverified"},
                **pairs["print"]["common"])
