"""Build linked records for the registered synthetic adapters, during execution or from a verified run."""
from hashlib import sha256
import json

from .contracts import ROOT, digest, save, validate
from .data.atlas import has_atlas_records, is_planned
from .data import LICENSE, snapshot
from .renderers.typefaces import FACES, FONT_SET
from .s9 import INPUTS, CAPABILITIES, STAGES, check_selection, check_candidate


def _record(kind, job, spec, approval, records, stamp, **fields):
    refs = []
    for parent in INPUTS[kind]:
        data = approval if parent == "approval" else records[parent]
        refs.append(dict(type=parent, id=data["id"], version=data["version"], sha256=digest(data)))
    return dict(id=kind+"-"+job, type=kind, version="0.3", created_at=stamp,
                approved_spec_hash=digest(spec), upstream=refs, **fields)


def _print_fonts(typefaces):
    """Style family and exact files for a native sheet. Jobs without a declared set used the Mac pair."""
    if typefaces is None:
        return "Avenir Next", [
            dict(id="AvenirNext", revision="sha256:e03834eefdb4164c2af2c35b985285eb4fd67ff8db54aaed3bdc6d9c8b7f3c3c"),
            dict(id="Georgia", revision="sha256:4f54eb299fccea7f103edeb0d92437359bfd4441811d53222b82b335369f6218")]
    if typefaces != FONT_SET:
        raise ValueError(f"Unknown typeface set {typefaces}")
    return "Liberation Sans", [dict(id=name, revision="sha256:" + value) for name, value in FACES.values()]


def select(spec, approval, job, references, stamp, *, historical=False, typefaces=None):
    source, raw = snapshot(spec)
    medium = spec["medium"]
    print_map = medium == "print"
    references.mkdir()
    save(references/"style.json", spec["style"])
    reference = sha256((references/"style.json").read_bytes()).hexdigest()
    records = {}

    def add(kind, **fields):
        records[kind] = _record(kind, job, spec, approval, records, stamp, **fields)

    if has_atlas_records(spec):
        from .atlas_records import fields
        for kind, values in fields(spec, source, raw).items():
            add(kind, **values)
        check_selection(spec, approval, records, root=ROOT, references=references)
        return records

    context = "Read-only projection of a completed synthetic job." if historical else "Single synthetic benchmark treatment."
    caps = sorted(CAPABILITIES[medium])
    profile = spec["style"]["profile_id"]
    layout = "spread" if print_map else "viewport"
    add("mapplan", medium=medium, task_clauses=["purpose"], stages=list(STAGES), limits=spec["limits"],
        assumptions=[context + " The adapter uses no random seed."],
        capabilities=caps)
    add("intent-ledger", brief_clauses=[dict(id="purpose", audience_task=spec["purpose"],
        audience=spec["audience"], priority="essential", evidence="MapSpec purpose and audience",
        uncertainty="Invented geometry, no operational use")], decisions=[dict(id="treatment",
        clause_ids=["purpose"], subject_ref="route", choices=[profile], selected=profile,
        reason="Retain the approved sibling style and every route vertex", sources=["synthetic"],
        author_role="planner", exception=None, requires_reapproval=False)])
    approved = {k: v for k, v in source["source"].items() if k != "approval"}
    add("source-manifest", sources=[dict(approved, permitted_use="local-synthetic-test")],
        crs=source["crs"], units="degrees", extent=source["extent"], required_features=source["features"],
        uncertainty_m=spec["geography"]["tolerance_m"], transformations=["EPSG:3395" if print_map else "EPSG:3857"],
        lineage=[approved["id"]])
    add("reference-catalog", assets=[dict(id="route-style", path="style.json", sha256=reference,
        creator="Chart Chandler", origin="synthetic", license=LICENSE, permitted_use="local-synthetic-test",
        genre="route", scale=12500, region_or_element="Meridian Reach trail and endpoints",
        positive="Deep forest route on pale sage", negative="Do not use a sage route on the same ground",
        principle=spec["style"]["principles"][0], exceptions=[], reviewer="Automated fixture check", revision=1)])
    roles = dict(forest="focus", river="water", sage="land", charcoal="label", sandstone="context")
    palette = [dict(id=k, role=roles[k], color=v, order=i) for i, (k, v) in enumerate(sorted(spec["style"]["palette"].items()))]
    add("style-profile", profile_id=profile, revision=1, scales=[12500], media=[medium], genre="route",
        palette=palette, encoding="nominal", typography=dict(family=_print_fonts(typefaces)[0] if print_map else "system-ui",
        size=10 if print_map else 16, unit="pt" if print_map else "px"),
        symbols=[dict(id="trail", shape="line", color_id="forest"), dict(id="stop", shape="circle", color_id="forest")],
        layers=[dict(id="route", role="focus", priority=1, visible=True)], label_rule="required",
        generalization_limit_m=0, layouts=[layout], allowed_deviations=[], license=LICENSE, reference_hashes=[reference])
    add("design-plan", profile_revision=1, decision_ids=["treatment"], medium=medium, layers=[dict(
        id="route", source_id=approved["id"], role="focus", field="id", symbol_id="trail", visible=True,
        generalization_m=0, rationale="All original vertices and endpoints retained")],
        scale=12500, extent=source["extent"], layout=layout, legend=["route"],
        accessibility=["redundant-symbols"] + ([] if print_map else ["keyboard", "text-alternative"]), capabilities=caps)
    check_selection(spec, approval, records, root=ROOT, references=references)
    return records


def candidate_id(spec, job, render_key):
    # The run is shared across repairs. The evidence identity belongs to one attempt.
    return "candidate-manifest-" + (render_key if is_planned(spec) else job)


def candidate(spec, approval, job, records, stamp, *, references, art, render_key):
    medium = spec["medium"]
    print_map = medium == "print"
    raw = (art/"run.json").read_bytes()
    run = validate("run-manifest", json.loads(raw))
    if (run["spec_sha256"] != digest(spec) or run["approval_sha256"] != digest(approval)
            or run["source_sha256"] != approval["source_sha256"] or "run.json" in run["sha256"]):
        raise ValueError("Render differs from approved inputs")
    tools = [dict(id=k, revision=v) for k, v in sorted(run["versions"].items())]
    fonts = [dict(id="system-ui", revision="browser fallback, unpinned"),
             dict(id="Georgia", revision="browser fallback, unpinned")]
    if print_map and not has_atlas_records(spec):
        family, fonts = _print_fonts(run["versions"].get("typefaces"))
        if records["style-profile"]["typography"]["family"] != family:
            raise ValueError("Rendered typefaces differ from the selected style")
    files = run["sha256"] | {"run.json": sha256(raw).hexdigest()}
    item = _record("candidate-manifest", job, spec, approval, records, stamp, run_id=job, attempt_id=render_key,
        selection=dict(design_id=records["design-plan"]["id"], reason="Only registered Meridian Reach treatment"),
        medium=medium, exploration_seed=0, render_seed=0, adapter="pyqgis" if print_map else "maplibre",
        tools=tools, fonts=fonts, artifacts=[dict(path=k, sha256=v) for k, v in sorted(files.items())], status="candidate")
    if has_atlas_records(spec):
        from .atlas_records import PROFILE, adapter, label_font, spec_fonts
        item.update(id=candidate_id(spec, job, render_key), contract_profile=PROFILE, adapter=adapter(spec),
                    fonts=spec_fonts(spec, label_font(records["style-profile"])))
        item["selection"]["reason"] = spec["medium_rationale"]
    check_candidate(spec, approval, {**records, "candidate-manifest": item},
                    root=ROOT, artifacts=art, references=references)
    return item


def copy_pending(root, binding, dest):
    """Copy the exact records inspected by A6. Never regenerate a worker timestamp."""
    from .evaluate import local
    from .evaluate.benchmark import _ledger, _verified
    from .s9 import SELECTION

    job, medium = binding["id"], binding["medium"]
    rows, _ = _ledger(root)
    row = next((r for r in rows if r["id"] == job), None)
    if row is None or "pending" not in binding:
        raise ValueError("Expected a verified pending job")
    _, stages, _, current = _verified(root, row, medium)
    if current != binding:
        raise ValueError("Changed worker binding")
    done = json.loads(row["done"])
    records = {}
    dest.mkdir()
    (dest/"references").mkdir()
    for stage, kinds in (("selection", [*SELECTION, "references/style"]), ("candidate", ["candidate-manifest"]),
                         ("evidence", ["qa-report"])):
        folder = stages[stage]
        manifest = local(folder.parent, "manifest.json").read_bytes()
        if sha256(manifest).hexdigest() != done[stage]["manifest"]:
            raise ValueError("Checkpoint changed during copy")
        files = json.loads(manifest)["files"]
        for kind in kinds:
            name = kind + ".json"
            path = folder/name
            blob = local(path.parent, path.name).read_bytes()
            if sha256(blob).hexdigest() != files[name]:
                raise ValueError("Record changed during copy")
            with (dest/name).open("xb") as stream:
                stream.write(blob)
            if kind != "references/style":
                records[kind] = digest(json.loads(blob))
    pins = binding["pending"]
    if records["candidate-manifest"] != pins["candidate_sha256"] or records["qa-report"] != pins["qa_sha256"]:
        raise ValueError("Copied reports differ from the review binding")
    return dict(job=job, medium=medium, render_checkpoint=binding["render_manifest_sha256"],
                original_qa=pins["evaluation_sha256"], records=records)
