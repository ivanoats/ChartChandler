"""Opt-in synthetic benchmark stages. No approval or package output."""
from datetime import datetime, timezone
import json
from time import sleep

from .contracts import ROOT, digest, save
from .data.atlas import has_atlas_records, is_trial
from .data import snapshot
from .design import plan
from .evaluate.pending import pending_report
from .records import candidate, candidate_id, select
from .renderers.batch import typefaces
from .s9 import SELECTION, check_candidate, check_pending, check_selection


def eligible(spec, approval):
    medium = spec["medium"]
    if medium not in {"web", "print"} or approval["reviewer"] != "TEST DOUBLE · synthetic benchmark only":
        return False
    if is_trial(spec):
        from .design.briefs import case_id, draft
        return digest(spec) == digest(draft(case_id(spec), medium))
    fixture = json.loads((ROOT / "examples" / f"fictional-{medium}.json").read_bytes())
    return digest(spec) == digest(dict(fixture, status="draft"))


def _stamp(approval):
    # The registry has microseconds. Wait for a representable S9 second instead of
    # backdating the first checkpoint or weakening the ordering check.
    approved = datetime.fromisoformat(approval["approved_at"])
    now = datetime.now(timezone.utc)
    if approved > now:
        raise ValueError("Approval is in the future")
    if approved > now.replace(microsecond=0):
        sleep(1 - now.microsecond / 1_000_000)
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read(folder, name):
    return json.loads((folder / (name + ".json")).read_bytes())


def _inputs(spec, inputs):
    source, raw = snapshot(spec)
    design = _read(inputs["design"], "design")
    if (source != _read(inputs["source"], "sources") or raw != (inputs["source"]/"snapshot.json").read_bytes()
            or design != plan(spec, source) or design["hierarchy"][0] != "route"):
        raise ValueError("Source or design differs from the approved route")
    if has_atlas_records(spec):
        from .design.planned import plan_for
        if _read(inputs["design"], "atlas") != plan_for(spec, json.loads(raw)):
            raise ValueError("Unapproved atlas frames")
    elif design["hierarchy"] != ["route"]:
        raise ValueError("Unexpected Meridian Reach layers")
    return design


def adapters(job, decision, stages):
    def selection(spec, inputs, output):
        _inputs(spec, inputs)
        approval = decision["approval"]
        native = spec["medium"] == "print" and not has_atlas_records(spec)
        records = select(spec, approval, job, output/"references", _stamp(approval),
                         typefaces=typefaces("sheet") if native else None)
        for name, record in records.items():
            save(output/(name + ".json"), record)

    def selected(spec, inputs):
        records = {name: _read(inputs["selection"], name) for name in SELECTION}
        if any(record["id"] != name + "-" + job for name, record in records.items()):
            raise ValueError("Selection belongs to a different job")
        check_selection(spec, decision["approval"], records, root=ROOT, references=inputs["selection"]/"references")
        return records

    def render(spec, inputs, output, *, repair=None):
        selected(spec, inputs)
        if repair is None:
            stages["render"](spec, inputs, output)
        else:
            stages["render"](spec, inputs, output, repair=repair)

    def record(spec, inputs, output):
        approval = decision["approval"]
        item = candidate(spec, approval, job, selected(spec, inputs), _stamp(approval),
                         references=inputs["selection"]/"references", art=inputs["render"],
                         render_key=inputs["render"].parent.name)
        save(output/"candidate-manifest.json", item)

    def inspect(spec, inputs):
        design = _inputs(spec, inputs)
        docs = selected(spec, inputs)
        item = _read(inputs["candidate"], "candidate-manifest")
        run = _read(inputs["render"], "run")
        if (item["run_id"] != job or item["attempt_id"] != inputs["render"].parent.name
                or item["id"] != candidate_id(spec, job, item["attempt_id"])
                or run["design_sha256"] != digest(design)
                or run["approval_sha256"] != decision["hash"]):
            raise ValueError("Unbound render attempt")
        docs["candidate-manifest"] = item
        check_candidate(spec, decision["approval"], docs, root=ROOT, artifacts=inputs["render"],
                        references=inputs["selection"]/"references")
        return docs

    def evaluate(spec, inputs, output):
        inspect(spec, inputs)
        return stages["evaluate"](spec, inputs, output)

    def verify(spec, inputs):
        docs = inspect(spec, inputs)
        docs["qa-report"] = _read(inputs["evidence"], "qa-report")
        check_pending(spec, decision["approval"], docs, original=_read(inputs["evaluate"], "evaluation"),
                      root=ROOT, artifacts=inputs["render"], references=inputs["selection"]/"references")
        return True

    def evidence(spec, inputs, output):
        report = pending_report(spec, _read(inputs["candidate"], "candidate-manifest"),
                                _read(inputs["evaluate"], "evaluation"), created_at=_stamp(decision["approval"]))
        save(output/"qa-report.json", report)
        verify(spec, dict(inputs, evidence=output))

    return dict(stages, selection=selection, render=render, candidate=record, evaluate=evaluate,
                evidence=evidence), verify
