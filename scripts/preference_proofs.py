"""Read paired synthetic proofs from a closed compare_design_clearance registry."""
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from chart_chandler.contracts import ROOT, canonical, digest, digest_bytes
from chart_chandler.design.offers import Explorer, build
from chart_chandler.intake import propose
from chart_chandler.runner import PLANNED_VERSION
from chart_chandler.runner.review_inputs import verified
from chart_chandler.workflow import Factory, gate

if __package__:
    from scripts.compare_design_clearance import measurements
    from scripts.proposal_trials import TEST_IDENTITY, require
else:
    from compare_design_clearance import measurements
    from proposal_trials import TEST_IDENTITY, require

_TOTALS = ("labels", "stream_hits", "road_hits", "water_hits", "leaders", "leader_total_pt",
           "stream_crossings", "road_crossings")


def _file(path):
    require(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
            "Expected a single local proof file")
    return path


def _directory(path):
    require(not path.is_symlink() and path.is_dir(), "Expected a local proof directory")
    return path


def _copy_job(source, target):
    # Only regular files and directories, even in nested checkpoints.
    target.mkdir()
    for path in _directory(source).iterdir():
        if not path.is_symlink() and path.is_dir():
            _copy_job(path, target / path.name)
        else:
            shutil.copyfile(_file(path), target / path.name)


def _snapshot(root, folder):
    # Factory can create or migrate ledgers. Give it only private copies.
    _directory(root)
    for name in ("jobs.sqlite3", "drafts.sqlite3"):
        require(not any(root.glob(name + "-*")), "Close the proof registry before sampling")
        shutil.copyfile(_file(root / name), folder / name)
    return Factory(folder)


def _candidate(spec, paths, *, repaired_from=False):
    report = json.loads((paths["evaluate"] / "evaluation.json").read_bytes())
    require(gate(spec, report) == ("repair" if repaired_from else "review"), "Unexpected QA verdicts")
    candidate = json.loads((paths["candidate"] / "candidate-manifest.json").read_bytes())
    hashes = {a["path"]: a["sha256"] for a in candidate["artifacts"]}
    sheets = measurements(spec, paths)
    require(len(sheets) == spec["reviewed_proposal"]["page_count"], "Missing proof sheet")
    pages = []
    for number in range(1, len(sheets) + 1):
        name = f"page-{number:02}.png"
        raw = (paths["render"] / name).read_bytes()
        require(digest_bytes(raw) == hashes.get(name), "Changed proof page")
        pages.append(raw)
    metrics = {key: sum(sheet[key] for sheet in sheets) for key in _TOTALS}
    return dict(candidate=digest(candidate), pages=pages, metrics=metrics)


def _proof(root, factory, db, option, variant, mode):
    rows = db.execute("SELECT id, done, version FROM jobs WHERE spec_hash=?", (option["spec_sha256"],)).fetchall()
    require(len(rows) == 1 and rows[0]["version"] == PLANNED_VERSION, "Expected one planned job per design")
    job = rows[0]["id"]
    require(isinstance(job, str) and re.fullmatch("[0-9a-f]{32}", job), "Invalid proof job ID")
    base = factory.jobs.runs / job
    _copy_job(root / job, base)
    # Verifies every checkpoint key, artifact, repair decision and QA binding, including attempt zero.
    current = verified(factory, job, db)
    require(current["approval"]["reviewer"] == TEST_IDENTITY and current["spec"] == option["spec"],
            "Expected a synthetic test proof of the offered design")
    paths = current["inputs"]
    final = _candidate(current["spec"], paths)
    done = json.loads(rows[0]["done"])
    first = None
    if "render-0" in done:
        require(variant == "ordinary", "Unexpected clearance repair")
        if mode == "repair":
            archived = {stage: base / "attempts" / done[stage + "-0"]["key"] / "artifacts"
                        for stage in ("candidate", "render", "evaluate")}
            first = _candidate(current["spec"], dict(paths, **archived), repaired_from=True)
    return first, final


def _series(root, factory, db, task, answers, variant, mode):
    folder = _directory(root / f"{task}-{variant}")
    if variant == "joint":
        answers = dict(answers, road_clearance=True, stream_clearance=True)
    expected = build(propose(answers), Explorer)
    record = _file(folder / "designs.json").read_bytes()
    require(record == canonical(expected) + b"\n" and len(expected["options"]) == 3, "Unexpected design offer")
    return {option["treatment"]["edition"]: _proof(root, factory, db, option, variant, mode)
            for option in expected["options"]}


def _matches(mode, ordinary, joint):
    if mode == "repair":
        return [(first, last) for first, last in ordinary.values() if first is not None]
    if mode == "design":
        baseline, *others = [last for _, last in joint.values()]
        return [(baseline, other) for other in others]
    require(ordinary.keys() == joint.keys(), "Different clearance editions")
    return [(ordinary[key][1], joint[key][1]) for key in ordinary]


def pairs(root: Path, mode: str):
    """Rebuild the offers and measure verified pages. Ignore all cached measurements and paths."""
    require(mode in ("repair", "design", "clearance"), "Unknown comparison")
    samples = []
    with TemporaryDirectory() as folder:
        factory = _snapshot(root, Path(folder))
        with factory.jobs.snapshot() as db:
            for task in ("crossings", "woodland"):
                answers = json.loads((ROOT / f"examples/agents/{task}.json").read_bytes())
                if "water" not in answers["needs"]:
                    answers["needs"].append("water")
                ordinary = {} if mode == "design" else _series(root, factory, db, task, answers, "ordinary", mode)
                joint = {} if mode == "repair" else _series(root, factory, db, task, answers, "joint", mode)
                for baseline, alternative in _matches(mode, ordinary, joint):
                    samples.append(dict(task=answers["purpose"], audience=answers["audience"],
                                        baseline=baseline, alternative=alternative))
    require(samples, "No matching proofs")
    return samples
