"""S13 software rehearsal. No respondent interface, model adapter or review authority."""
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
import shutil
from tempfile import TemporaryDirectory, mkdtemp

from . import pilot_report
from .contracts import WORKSPACE, canonical, digest, save
from .evaluate import pilot_metrics, pilot_oracle
from .intake import propose
from .intake.bridge import drafts
from .pilot_schedule import SLOTS, deck, schedule, score, simulate
from .runner import PLANNED_VERSION, _checked, _hashes
from .runner.review_inputs import verified
from .workflow import Factory

DEFAULT_SEED = 13001
IDENTITY = "TEST DOUBLE · S13 offline software rehearsal only"
CONDITIONS = {
    "deterministic": "enabled",
    "single-agent": "unavailable · model execution disabled",
    "specialized-no-critic": "unavailable · model execution disabled",
    "specialized-with-critic": "unavailable · models and learned critic disabled",
    "professional-reference": "unavailable · no matched, rights-cleared independent references",
}


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _freeze(seed):
    if not (pilot_oracle.ROOT / "fixtures/oracles/s13.json").is_file():
        raise ValueError("The S13 rehearsal requires a private task roster excluded from public builds")
    cases = pilot_oracle.cases()
    assignments = schedule(cases, seed)
    specs, briefs = {}, []
    for case in cases:
        # Only intake requirements cross the producer boundary.
        proposal = propose(case["requirements"])
        spec, = drafts(proposal)
        design = proposal["design"]
        _require(spec["medium"] == "print" and design["scale"] == case["scale"]
                 and 1 <= design["page_count"] <= 3 and spec["limits"]["max_cost_usd"] == 0,
                 "Unsupported holdout or budget")
        specs[case["id"]] = spec
        briefs.append(dict(id=case["id"], family=case["family"], task_sha256=digest(case),
                           requirements_sha256=digest(case["requirements"]), proposal_sha256=digest(proposal),
                           spec_sha256=digest(spec), sources=spec["sources"], scale=case["scale"],
                           layout=design["family"], pages=design["page_count"], limits=spec["limits"]))
    _require(len({b["spec_sha256"] for b in briefs}) == 12 and len({b["scale"] for b in briefs}) >= 3,
             "Collapsed brief or scale coverage")
    _require(len({digest(b["limits"]) for b in briefs}) == 1, "Unmatched budgets")
    tools = {name: version(name) for name in ("chart-chandler", "reportlab", "pypdfium2", "pypdf",
                                             "pdfplumber", "pdfminer.six", "pyproj", "shapely", "pillow")}
    protocol = dict(version="s13-plan-1", mode="software-rehearsal", seed=seed, medium="print",
                    human_participation=False, collection=False, model_calls=0, max_cost_usd=0,
                    conditions=CONDITIONS.copy(), worker=PLANNED_VERSION, briefs=briefs,
                    oracle_sha256=digest(cases), schedule_sha256=digest(assignments),
                    exploration_seed=0, render_seed=0, analysis=pilot_metrics.plan(),
                    tools=tools, python=platform.python_version(),
                    stop_rule="Halt on failed or missing final machine checks, altered pins or exceeded budgets. "
                              "Only VIS-01 and RUN-01 may remain unverified. No acceptance or release.")
    return protocol, specs, {case["id"]: case for case in cases}, assignments


def plan(seed=DEFAULT_SEED):
    return _freeze(seed)[0]


def _gate(spec, qa):
    checks = qa["checks"]
    expected = {name: ("unverified" if name in ("VIS-01", "RUN-01") else "pass")
                for name in spec["acceptance_checks"]}
    _require(len(checks) == len(expected) and {c["id"]: c["verdict"] for c in checks} == expected
             and not qa["human_review_refs"], "Final evidence violates the rehearsal stop rule")


def _baseline(factory, brief, spec):
    draft = factory.store.create(spec)
    approval = factory.authority.approve(draft["id"], brief["spec_sha256"], IDENTITY)
    job = factory.enqueue(approval["id"])
    factory.work(job)
    return _evidence(factory, brief, spec, job, approval)


def _evidence(factory, brief, spec, job, approval=None):
    result = factory.jobs.status(job)
    _require(result["state"] == "BLOCKED" and "evidence" in result["outputs"],
             f"Job {job} failed before the review stop")
    with factory.jobs._transaction() as db:
        item = verified(factory, job, db)
    _require((approval is None or item["approval"] == approval) and item["approval"]["reviewer"] == IDENTITY
             and item["spec"] == spec and item["recovery"] is False,
             "Changed execution scope or interrupted baseline")
    _gate(spec, item["qa"])
    events = factory.jobs.events(job)
    elapsed = events[-1]["at"] - events[0]["at"]
    _require(0 <= elapsed <= brief["limits"]["max_runtime_seconds"], "Job outside time budget")
    attempts = []
    repairs = len(result.get("decisions", []))
    for index in range(repairs + 1):
        suffix = f"-{index}" if index < repairs else ""
        candidate = json.loads(factory.jobs.artifact(job, "candidate" + suffix, "candidate-manifest.json"))
        qa = json.loads(factory.jobs.artifact(job, "evidence" + suffix, "qa-report.json"))
        _require(qa["candidate_hash"] == digest(candidate) and candidate["exploration_seed"] == 0
                 and candidate["render_seed"] == 0, "Unbound attempt or changed seeds")
        attempts.append(dict(attempt=candidate["attempt_id"], candidate_sha256=digest(candidate),
                             qa_sha256=digest(qa), verdicts={c["id"]: c["verdict"] for c in qa["checks"]},
                             tools=candidate["tools"], fonts=candidate["fonts"]))
    binding = item["binding"]
    sheets = [f"page-{number:02}.png" for number in range(1, brief["pages"] + 1)]
    _require(set(sheets) == {k for k in binding["artifacts"] if k.endswith(".png")}, "Missing map sheets")
    return dict(brief=brief["id"], condition="deterministic", binding=binding, sheets=sheets,
                attempts=attempts, charges=result["repairs"], elapsed_seconds=round(elapsed, 3),
                cost_usd=0, model_calls=0, events_sha256=item["events_sha256"], worker_state=result["state"])


def _export(factory, output, cases, rows, records):
    from .pilot_preview import html
    lookup = {(r["brief"], r["condition"]): r for r in records}
    by_code = {row["code"]: lookup[row["brief"], row["condition"]] for row in rows}
    for index, slot in enumerate(SLOTS, 1):
        directory = output / f"{index:02}"
        (directory / "maps").mkdir(parents=True)
        public = deck(rows, slot, cases, lookup)
        for item in public["items"]:
            source = by_code[item["code"]]
            binding = source["binding"]
            for name, target in zip(source["sheets"], item["sheets"], strict=True):
                data = factory.jobs.artifact(binding["job_id"], "render", name)
                _require(sha256(data).hexdigest() == binding["artifacts"][name], "Changed sheet")
                (directory / target).write_bytes(data)
        save(directory / "deck.json", public)
        (directory / "index.html").write_text(html(public), encoding="utf-8")


def _controls(cases, rows, seed):
    answers = simulate(rows, cases, seed)
    analysis = pilot_metrics.summarize(score(rows, cases, answers), seed=seed)
    return dict(version="s13-simulation-1", generated=True, answers=answers, analysis=analysis)


def rehearse(seed=DEFAULT_SEED, *, progress=None):
    protocol, specs, cases, rows = _freeze(seed)
    parent = _checked(WORKSPACE / "runs")
    parent.mkdir(exist_ok=True)
    root = Path(mkdtemp(dir=parent, prefix="s13-pilot-"))
    private = root / "operator"
    private.mkdir()
    save(private / "plan.json", protocol)
    save(private / "assignments.json", rows)
    if progress:
        progress(str(root))
    current = None
    try:
        factory = Factory(private / "registry")
        records = []
        for brief in protocol["briefs"]:
            current = brief["id"]
            record = _baseline(factory, brief, specs[current])
            records.append(record)
            save(private / "evidence.json", records)
            if progress:
                progress(f"{current} · {len(record['attempts'])} attempts · {record['elapsed_seconds']} s")
        current = "export"
        _require(_freeze(seed)[0] == protocol, "Plan changed during rehearsal")
        controls = _controls(cases, rows, seed)
        save(private / "software-controls.json", controls)
        (private / "index.html").write_text(pilot_report.html(protocol, records, controls), encoding="utf-8")
        _export(factory, root / ".staging", cases, rows, records)
        (root / ".staging").rename(root / "decks")
        files = _hashes(root)
        manifest = dict(version="s13-rehearsal-1", plan_sha256=digest(protocol), files=files,
                        outcome="software-checks-only", human_participation=False, accepted=False)
        (root / "manifest.json").write_bytes(canonical(manifest))
        return dict(directory=str(root), report=str(private / "index.html"),
                    manifest_sha256=digest(manifest), preview=str(root / "decks/01/index.html"),
                    briefs=len(records), attempts=sum(len(r["attempts"]) for r in records),
                    outcome=manifest["outcome"], accepted=False)
    except Exception as error:
        save(private / "halt.json", dict(brief=current, reason=str(error), accepted=False))
        raise ValueError(f"Rehearsal halted at {current} in {root}: {error}") from error


def verify(directory, expected):
    """Read only. Require the digest retained separately by the operator."""
    root = _checked(Path(directory))
    raw = _checked(root / "manifest.json").read_bytes()
    _require(sha256(raw).hexdigest() == expected, "Unexpected rehearsal manifest")
    manifest = json.loads(raw)
    actual = _hashes(root)
    del actual["manifest.json"]
    _require(actual == manifest["files"] and manifest["version"] == "s13-rehearsal-1"
             and manifest["outcome"] == "software-checks-only"
             and manifest["accepted"] is False and manifest["human_participation"] is False,
             "Changed rehearsal evidence")
    private = root / "operator"
    frozen = json.loads((private / "plan.json").read_bytes())
    protocol, specs, cases, rows = _freeze(frozen["seed"])
    _require(digest(protocol) == digest(frozen) == manifest["plan_sha256"], "Plan or environment drift")
    controls = _controls(cases, rows, frozen["seed"])
    for name, value in (("assignments", rows), ("software-controls", controls)):
        _require((private / (name + ".json")).read_bytes() == canonical(value) + b"\n",
                 "Cannot reproduce " + name)
    records = json.loads((private / "evidence.json").read_bytes())
    jobs = [r["binding"]["job_id"] for r in records]
    _require(len(jobs) == len(set(jobs)) == 12, "Incomplete or repeated baseline job")
    # Open the ledger in a disposable copy. SQLite may otherwise change the
    # sealed files when it opens the write-ahead log or initializes tables.
    with TemporaryDirectory() as scratch:
        copy = Path(scratch)
        factory = Factory(shutil.copytree(private / "registry", copy / "registry"))
        with factory.jobs._transaction() as db:
            _require({r[0] for r in db.execute("SELECT id FROM jobs")} == set(jobs)
                     and not db.execute("SELECT 1 FROM owner_reviews LIMIT 1").fetchone(),
                     "Unexpected job or review in rehearsal registry")
        for brief, job, record in zip(protocol["briefs"], jobs, records, strict=True):
            observed = _evidence(factory, brief, specs[brief["id"]], job)
            _require(canonical(observed) == canonical(record), "Changed job evidence")
        _export(factory, copy / "decks", cases, rows, records)
        _require(_hashes(copy / "decks") == _hashes(root / "decks"), "Changed blinded deck")
    _require((private / "index.html").read_bytes() == pilot_report.html(protocol, records, controls).encode(),
             "Changed operator report")
    return dict(verified_files=len(actual), manifest_sha256=expected, accepted=False,
                outcome="software-checks-only")
