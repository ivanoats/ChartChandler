"""Closed set of local adapters. No user-supplied commands, paths or network sources."""
import hashlib
import json
import platform
from pathlib import Path
from importlib.metadata import version

from .approval import Approvals, RENDER_CONTRACT
from .contracts import ROOT, digest, require_web_workspace, save, validate
from .data import snapshot
from .data.atlas import PROFILES as ATLAS_PROFILES, has_atlas_records, is_planned, is_trial
from .data.guide import GUIDES
from .design import plan
from .design.atlas import standard_layout
from .runner import AGENT_VERSION, PENDING_VERSION, PLANNED_VERSION, Runner, wait_process
from .runner.policies import EVIDENCE, SALISH_VERSION, VISUAL_VERSION, for_version
from . import agent_records, pending as benchmark
from .store import DraftStore


def hashes(directory):
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError("Links are forbidden in a candidate")
        if path.is_file():
            with path.open("rb") as stream:
                result[path.relative_to(directory).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def source(spec, inputs, output):
    manifest, raw = snapshot(spec)
    save(output / "sources.json", manifest)
    if spec["style"]["profile_id"] in GUIDES:
        from .data.guide import unpack
        unpack(raw, output)
    else:
        (output / "snapshot.json").write_bytes(raw)


def _atlas_plan(spec, raw, sources):
    if has_atlas_records(spec):
        from .design.planned import plan_for
        return plan_for(spec, json.loads(raw))
    return standard_layout(json.loads(raw), sources["extent"], spec["sources"][0]["uri"])


def design(spec, inputs, output):
    sources = json.loads((inputs["source"] / "sources.json").read_bytes())
    save(output / "design.json", validate("design-plan", plan(spec, sources)))
    if spec["style"]["profile_id"] in ATLAS_PROFILES:
        raw = (inputs["source"] / "snapshot.json").read_bytes()
        save(output / "atlas.json", _atlas_plan(spec, raw, sources))
    elif spec["style"]["profile_id"] in GUIDES:
        from .design.guide import build_guide
        save(output / "guide.json", build_guide(spec["title"], inputs["source"], profile_id=spec["style"]["profile_id"]))


def web_bundle(spec, raw, output):
    require_web_workspace()
    dist = ROOT / "apps/map-export/dist"
    if not (dist / "index.html").is_file() or dist.is_symlink():
        raise ValueError("Build the static web adapter with pnpm build first")
    files = hashes(dist)
    if "assets/licenses.txt" not in files or "maplibre-gl" not in (dist / "assets/licenses.txt").read_text():
        raise ValueError("Rebuild the offline map with its third-party notices")
    for name in files:
        if name not in {"index.html", "assets/licenses.txt"} and not (name.startswith("assets/") and name.endswith((".js", ".css"))):
            raise ValueError("Unexpected static asset")
        path = output / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes((dist / name).read_bytes())
    (output / "data.geojson").write_bytes(raw)
    # Minimize the web payload. Never export the reviewer identity or private intake.
    save(output / "brief.json", {k:spec[k] for k in ("title", "purpose", "geography", "style")})
    return {package: json.loads((dist.parent / "node_modules" / package / "package.json").read_bytes())["version"]
            for package in ("maplibre-gl", "vite")}


def repair_labels(spec, report, round_number):
    """Select a fixed placement strategy, never execute text from an observation."""
    if spec["style"]["profile_id"] not in ATLAS_PROFILES or report["accepted"]:
        return None
    placements = {1: "alternates", 2: "leaders"}
    if round_number not in placements:
        return None
    checks = {c["id"]: c["verdict"] for c in report["checks"] if c["severity"] == "blocking"}
    if (len(checks) != len(report["checks"]) or set(checks) != set(spec["acceptance_checks"])
            or checks.get("LBL-01") != "fail"):
        return None
    for key, verdict in checks.items():
        if key == "LBL-01" or verdict == "pass":
            continue
        if key not in {"RUN-01", "VIS-01"} or verdict != "unverified":
            return None
    return {"placement": placements[round_number]}


def gate(spec, report):
    """Say what may follow the independent checks: a label repair, a review or nothing."""
    checks = report["checks"]
    verdicts = {c["id"]: c["verdict"] for c in checks if c["severity"] == "blocking"}
    if len(verdicts) != len(checks) or set(verdicts) != set(spec["acceptance_checks"]):
        return "blocked"
    if repair_labels(spec, report, 1):
        return "repair"
    if not report["accepted"] and all(
        v == ("unverified" if k in {"VIS-01", "RUN-01"} else "pass")
        for k, v in verdicts.items()
    ):
        return "review"
    return "blocked"


def stages(decision):
    def render(spec, inputs, output, *, repair=None):
        sources = json.loads((inputs["source"] / "sources.json").read_bytes())
        design_plan = json.loads((inputs["design"] / "design.json").read_bytes())
        manifest, raw = snapshot(spec)
        if manifest != sources or design_plan != plan(spec, sources):
            raise ValueError("Stage mismatch")
        if design_plan["profile"] in ATLAS_PROFILES:
            from .renderers.atlas import render_atlas
            atlas = json.loads((inputs["design"] / "atlas.json").read_bytes())
            if ((inputs["source"] / "snapshot.json").read_bytes() != raw or
                    atlas != _atlas_plan(spec, raw, sources)):
                raise ValueError("Atlas plan mismatch")
            (output / "data.geojson").write_bytes(raw)
            save(output / "atlas.json", atlas)
            versions = render_atlas(spec, atlas, output, repair=repair)
            versions["placement"] = repair["placement"] if repair else (
                "leaders" if is_trial(spec) else "preferred")
            if versions.get("preparation") != "survey":
                versions["pyproj"] = version("pyproj")
        elif repair is not None:
            raise ValueError("Unsupported repair")
        elif design_plan["profile"] in GUIDES:
            from .design.guide import build_guide
            from .renderers.guide import render_guide
            guide = json.loads((inputs["design"] / "guide.json").read_bytes())
            if guide != build_guide(spec["title"], inputs["source"], profile_id=spec["style"]["profile_id"]):
                raise ValueError("Guide plan mismatch")
            versions = render_guide(spec, guide, inputs["source"], output)
        elif (inputs["source"] / "snapshot.json").read_bytes() != raw or design_plan["hierarchy"] != ["route"]:
            raise ValueError("Stage mismatch")
        elif spec["medium"] == "print":
            from .renderers import print as paper
            adapter = paper.render if sources["crs"] == "LOCAL_TEST_METRES" else paper.render_geographic
            versions = adapter(spec, json.loads(raw), output, wait_process=wait_process)
        else:
            versions = web_bundle(spec, raw, output)
        if spec["medium"] == "web":
            # Single-file exports travel independently of the project tree.
            page = output / "index.html"
            with page.open("a", encoding="utf-8") as html:
                html.write("\n<!-- ChartChandler viewer code (excludes map data and third-party assets)\n")
                html.write((ROOT / "LICENSE").read_text(encoding="utf-8"))
                html.write("-->\n")
        versions.update(factory=version("chart-chandler"), factory_python=platform.python_version())
        manifest = dict(version="0.1", spec_sha256=digest(spec), approval_sha256=decision["hash"],
                        source_sha256=digest(sources), design_sha256=digest(design_plan),
                        versions=versions, sha256=hashes(output))
        save(output / "run.json", validate("run-manifest", manifest))

    def evaluate(spec, inputs, output):
        if spec["style"]["profile_id"] in ATLAS_PROFILES:
            from .evaluate.atlas import inspect_atlas
            return inspect_atlas(spec, inputs["render"], inputs["source"])
        if spec["style"]["profile_id"] in GUIDES:
            from .evaluate.guide import inspect_guide
            return validate("qa-report", inspect_guide(spec, inputs["render"], inputs["source"]))
        from .evaluate import evaluate as inspect_candidate
        report = inspect_candidate(spec, inputs["render"], ROOT)
        return validate("qa-report", report)

    return {"source":source, "design":design, "render":render, "evaluate":evaluate}


class Factory:
    def __init__(self, runs: Path, *, lease_seconds=30):
        self.jobs = Runner(runs, lease_seconds=lease_seconds)
        self.store = DraftStore(runs / "drafts.sqlite3")
        self.authority = Approvals(self.store)

    def approve_agents(self, approval_id, identity, *, critic, repair, visual=False, design=None, budget_sha256=None):
        """Record a person's permission for two named agents, on top of an approved draft."""
        record = self.authority.load(approval_id)
        draft = self.store.get(record.get("draft_id", ""))
        if not draft or not self.authority.verify(draft["spec"], record):
            raise ValueError("Approve the draft first")
        if not agent_records.eligible(draft["spec"]):
            raise ValueError("Agents only work on synthetic planned print maps without the stream experiments")
        return self.authority.approve_agents(record, identity, critic=critic, repair=repair,
                                             visual=visual, design=design, budget_sha256=budget_sha256)

    def enqueue(self, approval_id, *, pending=False):
        record = self.authority.load(approval_id)
        if "agents" in record:
            draft = self.store.get(record["approval"]["draft_id"])
            if pending or not draft or not self.authority.verify_agents(draft["spec"], record):
                raise ValueError("Approval no longer valid")
            worker = VISUAL_VERSION if record["version"] == "agents-2" else AGENT_VERSION
            return self.jobs.enqueue(draft["spec"], record, version=worker)
        draft = self.store.get(record["draft_id"])
        if not draft or not self.authority.verify(draft["spec"], record):
            raise ValueError("Approval no longer valid")
        if is_planned(draft["spec"]):
            if pending:
                raise ValueError("Planned maps use the proposal worker")
            return self.jobs.enqueue(draft["spec"], record, version=PLANNED_VERSION)
        if is_trial(draft["spec"]) and not pending:
            raise ValueError("Registered reading tasks require pending execution")
        if pending:
            if not benchmark.eligible(draft["spec"], record):
                raise ValueError("Pending execution is restricted to the isolated synthetic benchmarks")
            return self.jobs.enqueue(draft["spec"], record, version=PENDING_VERSION)
        return self.jobs.enqueue(draft["spec"], record, version=RENDER_CONTRACT)

    def work(self, job_id, team=None):
        """Run a job. Only a job approved for agents takes a team, and it cannot run without one."""
        version_id = self.jobs.version(job_id)
        if version_id == SALISH_VERSION:
            from . import salish
            if team is not None:
                raise ValueError("Public proofs cannot run agents")
            return self.jobs.run(job_id, salish.stages(), version=version_id, verify=salish.verify,
                                 verify_evidence=salish.verify_evidence)
        if version_id != RENDER_CONTRACT and version_id not in EVIDENCE:
            raise ValueError("Incompatible worker version. Preserve the job and obtain a fresh approval.")
        policy = for_version(version_id)
        if policy.agents != (team is not None):
            raise ValueError("This job needs its saved answers" if policy.agents else "This job does not use agents")
        pending = version_id == PENDING_VERSION
        planned = version_id == PLANNED_VERSION
        decision = {}

        def verify_agents(spec, record):
            if not self.authority.verify_agents(spec, record) or not agent_records.eligible(spec):
                return False
            if (version_id == VISUAL_VERSION) != (record["version"] == "agents-2"):
                return False
            decision["approval"] = record["approval"]
            decision["hash"] = digest(record["approval"])
            decision["grant"] = record
            return True

        def verify(spec, record):
            if not self.authority.verify(spec, record):
                return False
            if planned != is_planned(spec):
                return False
            if not pending and is_trial(spec):
                return False
            if pending and not benchmark.eligible(spec, record):
                return False
            decision["approval"] = record
            decision["hash"] = digest(record)
            return True

        if policy.agents:
            callbacks, inspect = benchmark.adapters(job_id, decision, stages(decision))

            identities = {}

            def verify_attempt(spec, inputs, *, history):
                return inspect(spec, inputs) and agent_records.check(
                    spec, decision["grant"], inputs, history, identities=identities)
            return self.jobs.run(job_id, callbacks | team.stages(decision, self.jobs.runs / job_id), verify=verify_agents,
                                 version=version_id, repair=agent_records.repair, verify_evidence=verify_attempt)
        if policy.recording:
            callbacks, verify_evidence = benchmark.adapters(job_id, decision, stages(decision))
            return self.jobs.run(job_id, callbacks, verify=verify, version=version_id,
                                 repair=repair_labels if planned else None,
                                 verify_evidence=verify_evidence)
        return self.jobs.run(job_id, stages(decision), verify=verify, version=RENDER_CONTRACT,
                             repair=repair_labels)
