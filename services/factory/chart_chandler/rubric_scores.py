"""Synthetic rubric controls for completed planned jobs, separate from owner decisions."""
from contextlib import ExitStack
import json

from .contracts import canonical, digest
from .evaluate import rubric
from .runner.review_inputs import recheck_files, verified


def _identity(binding):
    # Use the actual delivery artifact, excluding the run manifest and QA files.
    name = {"print": "atlas.pdf", "web": "index.html"}[binding["medium"]]
    return dict(candidate_sha256=binding["candidate_sha256"],
                artifact_sha256=binding["artifacts"][name], rubric_version=rubric.VERSION)


def template(factory, job, reviewer_id, scoring_round):
    """Return the exact pins without revealing any other reviewer's scores."""
    rubric.validate_slot(reviewer_id, scoring_round)
    with factory.jobs.snapshot() as db:
        current = verified(factory, job, db)
    return dict(**_identity(current["binding"]), reviewer_id=reviewer_id, round=scoring_round,
                scores=dict.fromkeys(rubric.DIMENSIONS), not_applicable={})


def _key(row):
    return (row["candidate_sha256"], row["artifact_sha256"], row["rubric_version"],
            row["reviewer_id"], row["round"])


def _check(row, current):
    rubric.validate(row)
    binding = current["binding"]
    if any(row[key] != value for key, value in _identity(binding).items()):
        raise ValueError("Score belongs to a different candidate, artifact or rubric")
    if "edge_matching" in row["not_applicable"]:
        atlas = json.loads((current["inputs"]["render"] / "atlas.json").read_bytes())
        if len(atlas["pages"]) > 1:
            raise ValueError("Adjacent sheets require edge matching")
    if "terrain_contrast" in row["not_applicable"]:
        data = json.loads((current["inputs"]["render"] / "data.geojson").read_bytes())
        if any(f["properties"]["kind"] == "contour" for f in data["features"]):
            raise ValueError("Contour layers require terrain contrast")


def record(factory, job, row):
    """Insert once. A retry returns only the submitted score's own receipt."""
    payload = canonical(row)
    row = json.loads(payload)
    with factory.jobs.snapshot() as db:
        current = verified(factory, job, db)
    _check(row, current)
    # Match owner review lock order. Keep the expensive assessment on the snapshot.
    with ExitStack() as locks, factory.jobs._transaction() as db:
        registry = locks.enter_context(factory.store.connect())
        registry.execute("BEGIN IMMEDIATE")
        recheck_files(factory, db, current)
        db.execute("""CREATE TABLE IF NOT EXISTS synthetic_rubric_scores (
            job TEXT NOT NULL REFERENCES jobs(id),
            candidate TEXT NOT NULL, artifact TEXT NOT NULL, version TEXT NOT NULL,
            reviewer TEXT NOT NULL, round INTEGER NOT NULL, payload BLOB NOT NULL,
            sha256 TEXT NOT NULL, PRIMARY KEY(candidate, artifact, version, reviewer, round))""")
        key = _key(row)
        existing = db.execute("""SELECT job, payload, sha256 FROM synthetic_rubric_scores WHERE
            candidate=? AND artifact=? AND version=? AND reviewer=? AND round=?""", key).fetchone()
        receipt = digest(row)
        if existing is None:
            db.execute("INSERT INTO synthetic_rubric_scores VALUES(?,?,?,?,?,?,?,?)",
                       (job, *key, payload, receipt))
        elif tuple(existing) != (job, payload, receipt):
            raise ValueError("Conflicting score for this reviewer and round")
    return dict(job=job, score_sha256=receipt, synthetic=True)


def report(factory, jobs, *, seed=0):
    """Compare only observed scores for the requested verified artifacts."""
    if type(seed) is not int or seed < 0:
        raise ValueError("Expected a nonnegative integer seed")
    if not jobs or len(set(jobs)) != len(jobs):
        raise ValueError("Select each job exactly once")
    rows, unscored = [], []
    with factory.jobs.snapshot() as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='synthetic_rubric_scores'").fetchone()
        for job in sorted(jobs):
            current = verified(factory, job, db)
            scores = db.execute("""SELECT candidate, artifact, version, reviewer, round, payload, sha256
                FROM synthetic_rubric_scores WHERE job=? ORDER BY round, reviewer""", (job,)).fetchall() if exists else []
            if not scores:
                unscored.append(job)
            for entry in scores:
                row = json.loads(entry["payload"])
                _check(row, current)
                if (tuple(entry[:5]) != _key(row) or entry["payload"] != canonical(row)
                        or entry["sha256"] != digest(row)):
                    raise ValueError("Stored score has changed")
                rows.append(row)
    return dict(synthetic=True, unscored=unscored, records=rows, rubric=rubric.config(),
                agreement=rubric.summarize(rows, seed=seed) if rows else None)
