"""ADR-044. One local public-data proof, with no release or packaging path."""
import json
from importlib.metadata import version
from pathlib import Path

from . import workspace
from .contracts import BASE_CHECKS, EXTRA_CHECKS, canonical, digest, save, validate
from .data import salish as data
from .runner.policies import SALISH_VERSION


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
        raise ValueError("The San Juan proof requires the source checkout")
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


def _proof(factory, spec):
    from .evaluate.salish import automated_pass
    jobs = factory.jobs
    job = jobs.enqueue(spec, permit(spec), version=SALISH_VERSION)
    result = factory.work(job)
    last = jobs.events(job)[-1]["detail"]
    if result["state"] != "BLOCKED" or last != "public proof awaits human review":
        raise ValueError(f"Proof {job} stopped at {last}. Inspect its local job events and evaluation.")
    report = json.loads(jobs.artifact(job, "evaluate", "evaluation.json"))
    if not automated_pass(report, spec["medium"]):
        raise ValueError(f"Failed independent checks on {job}")
    return job, report, jobs.runs / result["outputs"]["render"]


def build(output: Path):
    from .evaluate.salish import verify_pair
    from .workflow import Factory
    from .contracts import digest_bytes

    workspace.require_web_workspace()
    _, provenance = data.load()
    output.mkdir(parents=True, mode=0o700)
    factory = Factory(output / "runs")
    files = {"provenance.json": provenance}
    evidence = {}
    for medium, names in PRODUCTS.items():
        spec = draft(medium)
        primary, qa, first = _proof(factory, spec)
        repeat, repeated_qa, second = _proof(factory, spec)
        if qa != repeated_qa or not verify_pair(first, second, medium):
            raise ValueError(f"Different {medium} renders")
        for name in (*names, "run.json"):
            raw = factory.jobs.artifact(primary, "render", name)
            if raw != factory.jobs.artifact(repeat, "render", name):
                raise ValueError(f"Different {name} on repeat")
            files[name if name != "run.json" else f"{medium}-run.json"] = raw
        evidence[medium] = dict(primary=primary, repeat=repeat, spec=spec, qa=qa)
    for name, raw in files.items():
        with (output / name).open("xb") as stream:
            stream.write(raw)
    review = dict(version="san-juan-review-1", scope="local-review-only", evidence=evidence,
                  sha256={name: digest_bytes(raw) for name, raw in files.items()})
    raw = canonical(review) + b"\n"
    with (output / "review.json").open("xb") as stream:
        stream.write(raw)
    return dict(status="human review required", directory=str(output), review_sha256=digest_bytes(raw))


def record(directory, expected, reviewer, decision, notes):
    """Bind a local annotation to exactly the pair inspected. No changes to jobs or approvals."""
    from datetime import datetime, timezone
    from .contracts import digest_bytes

    def read(name):
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Expected regular proof file")
        return path.read_bytes()

    raw = read("review.json")
    if digest_bytes(raw) != expected or not reviewer.strip() or not notes.strip() or decision not in (
            "approve", "revise", "reject"):
        raise ValueError("Provide the original review digest, reviewer, decision and notes")
    review = json.loads(raw)
    names = {"provenance.json", "print-run.json", "web-run.json", *PRODUCTS["print"], *PRODUCTS["web"]}
    if (review["version"] != "san-juan-review-1" or review["scope"] != "local-review-only"
            or review["sha256"] != {name: digest_bytes(read(name)) for name in names}
            or review["sha256"]["provenance.json"] != data.PROVENANCE_SHA256):
        raise ValueError("Changed review files")
    receipt = dict(review_sha256=expected, reviewer=reviewer, decision=decision, notes=notes,
                   recorded=datetime.now(timezone.utc).isoformat(), scope="local-review-only")
    with (directory / "decision.json").open("xb") as stream:
        stream.write(canonical(receipt) + b"\n")
