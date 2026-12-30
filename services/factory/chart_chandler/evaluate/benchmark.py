"""Read-only A6 comparison for two completed local synthetic benchmark ledgers."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from pyproj import Transformer

from ..contracts import ROOT, validate
from ..s9 import check_pending
from . import compare_media, compare_print_runs, digest, evaluate, local, paper

LEGACY = "factory-0.3.1"
PENDING = "factory-0.3.1-pending"
_STAGES = {
    LEGACY: dict(source="SOURCING", design="DESIGNING", render="RENDERING", evaluate="EVALUATING"),
    PENDING: dict(source="SOURCING", design="DESIGNING", selection="SELECTING", render="RENDERING",
                  candidate="RECORDING", evaluate="EVALUATING", evidence="REVIEW_PENDING"),
}
_SELECTION = ("mapplan", "intent-ledger", "source-manifest", "reference-catalog", "style-profile", "design-plan")


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _read(path):
    return json.loads(path.read_bytes())


def _canonical(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def _events(events, interrupted, version=LEGACY):
    sequence = [("APPROVED", "queued")]
    for state in _STAGES[version].values():
        sequence.append((state, "start"))
        if state == "RENDERING" and interrupted:
            sequence.append((state, "recover"))
        sequence.append((state, "checkpoint"))
    sequence.append(("BLOCKED", "independent checks incomplete or failed"))
    _require(events == sequence, "Unexpected event trace or missing render recovery")


def _stage(base, stage, row, entry):
    key = entry["key"]
    _require(re.fullmatch("[0-9a-f]{64}", key), "Invalid checkpoint key")
    folder = base / "attempts" / key
    _require(not folder.is_symlink(), "Unsafe checkpoint directory")
    path = local(folder, "manifest.json")
    _require(digest(path) == entry["manifest"], "Changed checkpoint manifest")
    manifest = _read(path)
    _require(manifest["key"] == key and manifest["stage"] == stage
             and manifest["version"] == row["version"] and manifest["spec_sha256"] == row["spec_hash"],
             "Stage identity mismatch")
    files = folder / "artifacts"
    _require(files.is_dir() and not files.is_symlink(), "Missing stage artifacts")
    actual = {}
    for item in files.rglob("*"):
        _require(not item.is_symlink(), "Linked artifact")
        if not item.is_dir():
            _require(item.stat().st_nlink == 1, "Hard-linked artifact")
            actual[item.relative_to(files).as_posix()] = digest(local(item.parent, item.name))
    _require(actual and actual == manifest["files"], f"Changed {stage} artifacts")
    return files


def _database(root, name):
    path = local(root, name)
    _require(not any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal")),
             "Use a quiescent benchmark ledger")
    db = sqlite3.connect(path.absolute().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    return closing(db)


def _ledger(directory):
    with _database(directory, "jobs.sqlite3") as db:
        rows = db.execute("SELECT * FROM jobs ORDER BY rowid").fetchall()
        _require(len(rows) == 2, "Expected one recovery run and one baseline")
        version = rows[0]["version"]
        _require(version in _STAGES and version == rows[1]["version"], "Mixed or unknown benchmark versions")
        for index, row in enumerate(rows):
            events = db.execute("SELECT state,detail FROM events WHERE job=? ORDER BY id", (row["id"],))
            _events([tuple(e) for e in events], index == 0, version)
        return rows, db.execute("SELECT MAX(at) FROM events").fetchone()[0]


def _pending(root, row, spec, approval, done, stages, run, *, atlas_trial=False):
    """Verify authority, checkpoint identity and the complete pending graph before binding a form."""
    validate("approval", approval)
    with _database(root, "drafts.sqlite3") as db:
        record = db.execute("SELECT record FROM approvals WHERE id=?", (approval["id"],)).fetchone()
        draft = db.execute("SELECT spec_json,spec_sha256 FROM drafts WHERE id=?", (approval["draft_id"],)).fetchone()
    _require(record and draft and approval["reviewer"] == "TEST DOUBLE · synthetic benchmark only"
             and sha256(record["record"]).hexdigest() == row["approval_hash"]
             and _canonical(json.loads(draft["spec_json"])) == draft["spec_sha256"] == row["spec_hash"],
             "Missing or changed synthetic draft or approval")
    job = row["id"]
    prior = {}
    for stage in _STAGES[PENDING]:
        identity = [job, row["spec_hash"], row["approval_hash"], stage, PENDING, prior]
        _require(_canonical(identity) == done[stage]["key"], "Unbound checkpoint or changed stage order")
        prior[stage] = done[stage]["manifest"]
    inventory = {
        "source": {"sources.json", "snapshot.json"},
        "design": {"design.json", "atlas.json"} if atlas_trial else {"design.json"},
        "selection": {k+".json" for k in _SELECTION} | {"references/style.json"},
        "candidate": {"candidate-manifest.json"},
        "evaluate": {"evaluation.json"},
        "evidence": {"qa-report.json"},
    }
    for stage, expected in inventory.items():
        folder = stages[stage]
        _require({p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()} == expected,
                 f"Unexpected {stage} inventory")
    selection = stages["selection"]
    docs = {k: _read(selection/(k+".json")) for k in _SELECTION}
    candidate = docs["candidate-manifest"] = _read(stages["candidate"]/"candidate-manifest.json")
    qa = docs["qa-report"] = _read(stages["evidence"]/"qa-report.json")
    original = _read(stages["evaluate"]/"evaluation.json")
    check_pending(spec, approval, docs, original=original, root=ROOT, artifacts=stages["render"],
                  references=selection/"references")
    _require(all(docs[k]["id"] == k+"-"+job for k in (*_SELECTION, "candidate-manifest"))
             and _read(selection/"references/style.json") == spec["style"]
             and candidate["run_id"] == job and candidate["attempt_id"] == done["render"]["key"]
             and {t["id"]: t["revision"] for t in candidate["tools"]} == run["versions"],
             "Pending records do not identify the approved job, treatment and render")
    return dict(selection_manifest_sha256=done["selection"]["manifest"], candidate_sha256=_canonical(candidate),
                qa_sha256=_canonical(qa), evaluation_sha256=_canonical(original))


def _verified(root, row, medium):
    job = row["id"]
    _require(re.fullmatch("[0-9a-f]{32}", job), "Invalid job ID")
    base = root / job
    _require(row["state"] == "BLOCKED" and row["pending"] is None and not base.is_symlink()
             and not (base / "attempts").is_symlink(), "Ineligible job")
    spec_path, approval_path = local(base, "spec.json"), local(base, "approval.json")
    _require(digest(spec_path) == row["spec_hash"] and digest(approval_path) == row["approval_hash"],
             "Changed input or approval")
    spec, approval = _read(spec_path), _read(approval_path)
    fixture = _read(ROOT / f"examples/fictional-{medium}.json")
    _require(spec == dict(fixture, status="draft") and approval["spec_sha256"] == row["spec_hash"]
             and approval["max_cost_usd"] == 0, "Unexpected benchmark input or budget")
    done = json.loads(row["done"])
    _require(set(done) == _STAGES[row["version"]].keys(), "Incomplete job")
    _require({p.name for p in (base / "attempts").iterdir()} == {e["key"] for e in done.values()},
             "Unexpected extra attempt")
    stages = {stage: _stage(base, stage, row, item) for stage, item in done.items()}
    render = stages["render"]
    run = _read(render / "run.json")
    source = _read(stages["source"] / "sources.json")
    _require(run["spec_sha256"] == row["spec_hash"] and run["approval_sha256"] == row["approval_hash"]
             and run["source_sha256"] == _canonical(source) == approval["source_sha256"]
             and source["source"] == spec["sources"][0]
             and digest(stages["source"] / "snapshot.json") == source["source"]["sha256"]
             and run["design_sha256"] == _canonical(_read(stages["design"] / "design.json")),
             "Run manifest does not bind approved inputs")
    if medium == "web":
        _require(_read(render / "brief.json") == {k: spec[k] for k in ("title", "purpose", "style", "geography")},
                 "Web brief mismatch")
    _require(run["sha256"] == {p.relative_to(render).as_posix(): digest(p)
             for p in render.rglob("*") if p.is_file() and p != render / "run.json"},
             "Incomplete asset manifest")
    binding = dict(medium=medium, id=job, render_key=done["render"]["key"],
                   render_manifest_sha256=done["render"]["manifest"], run_sha256=digest(render/"run.json"),
                   artifacts=run["sha256"])
    if row["version"] == PENDING:
        binding["pending"] = _pending(root, row, spec, approval, done, stages, run)
    return spec, stages, run, binding


def _job(root, row, medium):
    spec, stages, run, _ = _verified(root, row, medium)
    render = stages["render"]
    # The original reports and a fresh independent evaluation must both qualify.
    for report in (_read(stages["evaluate"] / "evaluation.json"), evaluate(spec, render, ROOT)):
        checks = {c["id"]: c["verdict"] for c in report["checks"] if c["severity"] == "blocking"}
        pending = {"RUN-01", "VIS-01"} | ({"GEO-03"} if medium == "web" else set())
        _require(report["accepted"] is False and len(checks) == len(report["checks"])
                 and set(spec["acceptance_checks"]) <= checks.keys(), "Invalid or bypassed QA gate")
        for key, value in checks.items():
            if key not in pending and value == "unverified":
                raise RuntimeError(f"{medium} {key} unavailable")
            _require(value == ("unverified" if key in pending else "pass"), f"{medium} {key} ineligible")
    return render, run


def _pair(directory, medium):
    rows, _ = _ledger(directory)
    (first, a), (second, b) = [_job(directory, row, medium) for row in rows]
    for field in ("spec_sha256", "source_sha256", "design_sha256", "versions"):
        _require(a[field] == b[field], f"Different {medium} {field}")
    if medium == "web":
        _require(a["sha256"] == b["sha256"], "Web bundle changed between runs")
    else:
        comparison = compare_print_runs(first, second)
        _require(comparison["verdict"] == "pass", comparison["observation"])
    return (first, second), a["source_sha256"], rows[0]["version"]


def _crossing(print_dir, web_dir):
    """Test the web line against the measured print seam without inventing web sheets."""
    data = _read(web_dir / "data.geojson")
    route, = [f["geometry"]["coordinates"] for f in data["features"] if f["id"] == "route"]
    (a, b), = [(a, b) for a, b in zip(route, route[1:]) if a[0] <= -30 < b[0]]
    lat = a[1] + (-30 - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
    xy = Transformer.from_crs(4326, 3395, always_xy=True).transform(-30, lat)
    grid = _read(ROOT / "fixtures/oracles/synthetic.json")["projected"]
    spec = _read(ROOT / "examples/fictional-print.json")
    return paper.seam(print_dir / "left/map.pdf", print_dir / "right/map.pdf",
                      dict(grid, seam=xy), spec["print"], spec["title"]) + f", web {xy[1]:.2f} m"


def compare_benchmarks(print_dir: Path, web_dir: Path) -> dict:
    """Return separate evidence. Never modify or grant acceptance to individual jobs."""
    checks = []
    for key, expected, evidence, tolerance in [
        ("RUN-01", "Recovered and baseline outputs agree", "SQLite events, manifests and products", "exact"),
        ("GEO-02", "Paired route and stops agree", "map.gpkg and data.geojson", "1 m"),
        ("GEO-03", "Both sheets intersect the web route at the common meridian", "PDFs and data.geojson", "1 m"),
        ("VIS-01", "Owner review", "tests/acceptance/review.md", "rubric"),
    ]:
        checks.append(dict(id=key, expected=expected, evidence=evidence, tolerance=tolerance,
                           observation="Independent evidence pending", severity="blocking", verdict="unverified"))
    current = checks[0]
    try:
        printed, a, print_version = _pair(Path(print_dir), "print")
        web, b, web_version = _pair(Path(web_dir), "web")
        _require(print_version == web_version, "Mixed benchmark versions")
        _require(a == b, "No shared approved source snapshot")
        current.update(verdict="pass", observation="Four jobs, two recovered renders, identical print pixels and web files")
        current = checks[1]
        comparisons = [compare_media(p, w) for p, w in zip(printed, web)]
        for item in comparisons:
            _require(item["verdict"] == "pass", item["observation"])
        current.update(verdict="pass", observation=" / ".join(c["observation"] for c in comparisons))
        current = checks[2]
        seams = [_crossing(p, w) for p, w in zip(printed, web)]
        current.update(verdict="pass", observation=" / ".join(seams))
    except Exception as error:
        current.update(verdict="unverified" if isinstance(error, RuntimeError) else "fail",
                       observation=str(error)[:256] or type(error).__name__)
    return {"version": "0.1", "accepted": False, "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("print_dir", type=Path)
    parser.add_argument("web_dir", type=Path)
    args = parser.parse_args()
    result = compare_benchmarks(args.print_dir, args.web_dir)
    print(json.dumps(result, indent=2))
    raise SystemExit(int(any(c["verdict"] != "pass" for c in result["checks"] if c["id"] != "VIS-01")))
