"""ADR-044. One local public-data proof, with no release or packaging path."""
import json
import re
from importlib.metadata import version
from pathlib import Path

from . import workspace
from .contracts import BASE_CHECKS, EXTRA_CHECKS, canonical, digest, digest_bytes, save, validate
from .data import salish as data
from .runner import Blocked, Runner, _checked
from .runner.review_inputs import _read, checked_checkpoint
from .runner.policies import SALISH_REVIEW, SALISH_VERSION


def draft(medium):
    if medium not in ("print", "web"):
        raise ValueError("Choose print or web")
    printed = medium == "print"
    roles = {"land": "context", "crossing": "focus", **dict.fromkeys(data.TERMINALS, "reference")}
    return validate("mapspec", dict(
        version="0.1", id=f"san-juan-{medium}", title="San Juan Islands", synthetic=False,
        medium=medium, status="draft", audience="Visitors learning the geography of the islands",
        purpose="Locate four island terminals and trace the interisland ferry crossings",
        medium_rationale="Compare distances on one sheet" if printed else "Explore the shoreline offline",
        geography=dict(description="Central San Juan Islands, Washington", crs="EPSG:4326",
                       extent=[-123.076501818, 48.512551464, -122.815349863, 48.617325902], tolerance_m=10),
        sources=[dict(id="tiger", uri="fixtures/public/san-juan.geojson", sha256=data.DATA_SHA256,
                      license=data.LICENSE, snapshot="TIGER/Line 2025", approval="approved")],
        layers=[dict(id=k, source_id="tiger", role=r, required=True,
                     purpose=f"Locate {data.TERMINALS.get(k,k)} relative to the other islands")
                for k, r in roles.items()],
        style=dict(profile_id="island-crossings-v2", influences=[],
                   palette=dict(water="#D6E8EA", land="#F5F0DD", shore="#789992", ink="#173F48",
                                crossing="#AD3B24", departure="#125991", secondary="#516959", paper="#FFFFFF"),
                   principles=["Emphasize the crossings and label landings directly.",
                               "Retain small islands and distinguish terminals from line junctions.",
                               "Indicate westward departure for the direct Orcas to Friday Harbor trip."]),
        print=dict(trim_width_in=11, trim_height_in=8.5, bleed_in=.125, dpi=300, binding_side=None,
                   binding_safe_in=.375, other_safe_in=.375, formats=["PDF", "PNG"]) if printed else None,
        web=None if printed else dict(interaction=["pan", "zoom", "legend", "feature_details"], keyboard_access=True),
        acceptance_checks=sorted(BASE_CHECKS | EXTRA_CHECKS[medium] | {"LBL-01"}),
        limits=dict(max_cost_usd=0, max_runtime_seconds=1200, max_repairs_per_stage=1, max_repairs_total=1),
        restrictions=[data.WARNING, "Local proof only. Human review required. No publication."]))


def permit(spec):
    """The ledger's approval slot binds a proof request, never a decision about a map."""
    return dict(version="salish-proof-1", scope="local-review-only", spec_sha256=digest(spec),
                provenance_sha256=data.PROVENANCE_SHA256, max_cost_usd=0)


def verify(spec, request):
    if workspace.INSTALLED:
        raise Blocked("The San Juan proof requires the source checkout")
    if (spec.get("medium") not in ("print", "web") or canonical(spec) != canonical(draft(spec["medium"]))
            or canonical(request) != canonical(permit(spec))):
        return False
    data.load()
    return True


def _sources(spec):
    return dict(version="salish-1", source=spec["sources"][0], provenance_sha256=data.PROVENANCE_SHA256)


def source(spec, inputs, output):
    if not verify(spec, permit(spec)):
        raise ValueError("Unregistered public proof")
    raw, provenance = data.load()
    (output / "snapshot.json").write_bytes(raw)
    (output / "provenance.json").write_bytes(provenance)
    save(output / "sources.json", _sources(spec))


def _plan(spec, folder):
    from .design.islands import plan
    raw, provenance = data.load()
    if ((folder / "snapshot.json").read_bytes() != raw or (folder / "provenance.json").read_bytes() != provenance
            or (folder / "sources.json").read_bytes() != canonical(_sources(spec)) + b"\n"):
        raise ValueError("Changed source checkpoint")
    return plan(spec, json.loads(raw))


def design(spec, inputs, output):
    save(output / "design.json", _plan(spec, inputs["source"]))


def _manifest(spec, inputs, output):
    from .workflow import hashes
    from .renderers.print.vector import pdf_versions
    files = hashes(output)
    files.pop("run.json", None)
    versions = {name: version(name) for name in ("pyproj", "shapely")}
    if spec["medium"] == "print":
        versions.update(pdf_versions())
    return validate("run-manifest", dict(
        version="0.1", spec_sha256=digest(spec), approval_sha256=digest(permit(spec)),
        source_sha256=digest(_sources(spec)), design_sha256=digest(json.loads((inputs["design"] / "design.json").read_bytes())),
        versions=dict(worker=SALISH_VERSION, **versions), sha256=files))


def render(spec, inputs, output):
    from .renderers.islands import draw
    plan = _plan(spec, inputs["source"])
    if (inputs["design"] / "design.json").read_bytes() != canonical(plan) + b"\n":
        raise ValueError("Changed island plan")
    draw(spec, plan, output)
    save(output / "run.json", _manifest(spec, inputs, output))


def evaluate(spec, inputs, output):
    from .evaluate import salish
    return salish.evaluate(spec, inputs["render"], inputs["source"])


def stages():
    return dict(source=source, design=design, render=render, evaluate=evaluate)


def verify_evidence(spec, inputs):
    from .evaluate.salish import automated_pass
    output = inputs["render"]
    return (verify(spec, permit(spec))
            and (inputs["design"] / "design.json").read_bytes() == canonical(_plan(spec, inputs["source"])) + b"\n"
            and (output / "run.json").read_bytes() == canonical(_manifest(spec, inputs, output)) + b"\n"
            and automated_pass(json.loads((inputs["evaluate"] / "evaluation.json").read_bytes()), spec["medium"]))


PRODUCTS = {"print": ("atlas.pdf", "page-01.png"), "web": ("index.html",)}


def _checked_job(jobs, job, spec):
    """Read the four original checkpoints, never taking the reviewer copy as authority."""
    if not isinstance(job, str) or not re.fullmatch("[0-9a-f]{32}", job):
        raise ValueError("Invalid job reference")
    with jobs.snapshot() as db:
        row = jobs._row(db, job)
        event = db.execute("SELECT detail FROM events WHERE job=? ORDER BY id DESC LIMIT 1", (job,)).fetchone()
        last = event["detail"] if event else "missing events"
        done = json.loads(row["done"])
        if (row["version"] != SALISH_VERSION or row["state"] != "BLOCKED" or last != SALISH_REVIEW
                or any(row[k] is not None for k in ("pending", "lease", "expires"))
                or list(done) != list(stages())):
            raise ValueError(f"Proof {job} stopped at {last}. Inspect its local job events and evaluation.")
        base = _checked(jobs.runs / job)
        attempts = _checked(base / "attempts")
        saved = _read(base / "spec.json", row["spec_hash"])
        request = _read(base / "approval.json", row["approval_hash"])
        if canonical(saved) != canonical(spec) or not verify(saved, request):
            raise ValueError("Changed job inputs")
        manifests = {}
        inputs = {stage: checked_checkpoint(jobs, row, attempts, stage, item, manifests)
                  for stage, item in done.items()}
    if not verify_evidence(spec, inputs):
        raise ValueError(f"Invalid public proof evidence on {job}")
    qa = json.loads(jobs.artifact(job, "evaluate", "evaluation.json"))
    return qa, inputs["render"]


def _review(jobs, pairs):
    from .evaluate.salish import verify_pair

    _, provenance = data.load()
    files = {"provenance.json": provenance}
    evidence = {}
    for medium, names in PRODUCTS.items():
        spec = draft(medium)
        primary, repeat = pairs[medium]
        qa, first = _checked_job(jobs, primary, spec)
        repeated_qa, second = _checked_job(jobs, repeat, spec)
        if qa != repeated_qa or not verify_pair(first, second, medium):
            raise ValueError(f"Different {medium} renders")
        for name in (*names, "run.json"):
            raw = jobs.artifact(primary, "render", name)
            if raw != jobs.artifact(repeat, "render", name):
                raise ValueError(f"Different {name} on repeat")
            files[name if name != "run.json" else f"{medium}-run.json"] = raw
        evidence[medium] = dict(primary=primary, repeat=repeat, spec=spec, qa=qa)
    review = dict(version="san-juan-review-1", scope="local-review-only", evidence=evidence,
                  sha256={name: digest_bytes(raw) for name, raw in files.items()})
    return canonical(review) + b"\n", files


def build(output: Path):
    from .workflow import Factory

    workspace.require_web_workspace()
    data.load()
    output.mkdir(parents=True, mode=0o700)
    factory = Factory(output / "runs")
    pairs = {}
    for medium in PRODUCTS:
        spec = draft(medium)
        pair = []
        for _ in range(2):
            job = factory.jobs.enqueue(spec, permit(spec), version=SALISH_VERSION)
            factory.work(job)
            _checked_job(factory.jobs, job, spec)
            pair.append(job)
        pairs[medium] = pair
    raw, files = _review(factory.jobs, pairs)
    for name, content in files.items():
        with (output / name).open("xb") as stream:
            stream.write(content)
    with (output / "review.json").open("xb") as stream:
        stream.write(raw)
    return dict(status="human review required", directory=str(output), review_sha256=digest_bytes(raw))


def check_review(directory, expected):
    """Rebuild the exact review from the original jobs before recording a local decision."""
    runs = directory / "runs"
    ledger = runs / "jobs.sqlite3"
    if directory.is_symlink() or runs.is_symlink() or ledger.is_symlink() or not ledger.is_file():
        raise ValueError("Expected the original review directory and job ledger")

    def matches(name, raw):
        path = directory / name
        return (not path.is_symlink() and path.is_file() and path.stat().st_size == len(raw)
                and path.read_bytes() == raw)

    path = directory / "review.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Expected a regular review file")
    raw = path.read_bytes()
    if digest_bytes(raw) != expected:
        raise ValueError("Provide the original review digest")
    evidence = json.loads(raw)["evidence"]
    pairs = {m: (evidence[m]["primary"], evidence[m]["repeat"]) for m in PRODUCTS}
    rebuilt, files = _review(Runner(runs), pairs)
    if raw != rebuilt or not all(matches(name, blob) for name, blob in files.items()):
        raise ValueError("Changed review files or job evidence")


def record(directory, expected, reviewer, decision, notes):
    """Bind a local annotation to exactly the pair inspected. No changes to jobs or approvals."""
    from datetime import datetime, timezone

    if not reviewer.strip() or not notes.strip() or decision not in ("approve", "revise", "reject"):
        raise ValueError("Provide the reviewer, decision and notes")
    check_review(directory, expected)
    receipt = dict(review_sha256=expected, reviewer=reviewer, decision=decision, notes=notes,
                   recorded=datetime.now(timezone.utc).isoformat(), scope="local-review-only")
    with (directory / "decision.json").open("xb") as stream:
        stream.write(canonical(receipt) + b"\n")
