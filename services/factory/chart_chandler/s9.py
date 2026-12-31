"""Read-only v0.3 checks for a synthetic worker attempt.

The worker validates partial records. Validating a record cannot authorize an action.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import file_digest
import os
from pathlib import Path
import stat

from .contracts import digest, validate
from .data.atlas import has_atlas_records
from .data import snapshot
from .evaluate.pending import pending_report
from .evaluate.s9 import check_review


# Actual dependencies, not a set of references chosen by the submitted bundle.
INPUTS = {
    "mapplan": ("approval",),
    "intent-ledger": ("approval", "mapplan"),
    "source-manifest": ("approval",),
    "reference-catalog": ("approval",),
    "style-profile": ("reference-catalog",),
    "design-plan": ("mapplan", "intent-ledger", "source-manifest", "style-profile"),
    "candidate-manifest": ("design-plan", "intent-ledger", "source-manifest", "style-profile"),
    "qa-report": ("candidate-manifest",),
    "review-decision": ("candidate-manifest", "qa-report"),
    "run-manifest": ("approval", "candidate-manifest", "qa-report", "review-decision"),
}
STAGES = dict(source="source-manifest", design="design-plan", render="candidate-manifest",
              evaluate="qa-report", review="review-decision")
CAPABILITIES = {
    "print": {"pdf", "png", "gpkg", "qgz"},
    "web": {"offline", "geojson", "keyboard_access", "pan", "zoom", "legend",
            "feature_details", "layer_toggle"},
}


@dataclass(frozen=True)
class Evidence:
    """Pins supplied from trusted stores by the caller, never from candidate JSON."""
    registry_hash: str
    candidate_hash: str
    qa_hash: str
    review_hash: str
    run_hash: str
    scope: str


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _index(items, key="id"):
    result = {item[key]: item for item in items}
    _require(len(result) == len(items), f"Duplicate {key}")
    return result


def _instant(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _graph(spec, approval, documents, inventory, *, atlas=False):
    _require(set(documents) == inventory.keys(), "Incomplete contract inventory")
    scope = digest(spec)
    ids = {approval["id"], spec["id"]}
    records = {"approval": approval}
    times = {"approval": datetime.fromisoformat(approval["approved_at"])}
    for kind, parents in inventory.items():
        modified = {"style-profile", "source-manifest", "design-plan", "candidate-manifest"}
        prefix = "v0.3-atlas/" if atlas and kind in modified else "v0.3/"
        doc = validate(prefix + kind, documents[kind])
        _require(doc["id"] not in ids and doc["approved_spec_hash"] == scope, f"Invalid scope or ID in {kind}")
        ids.add(doc["id"])
        times[kind] = _instant(doc["created_at"])
        refs = _index(doc["upstream"], "type")
        _require(set(refs) == set(parents), f"Incorrect inputs for {kind}")
        for parent in parents:
            data = records[parent]
            expected = dict(type=parent, id=data["id"], version=data["version"], sha256=digest(data))
            _require(refs[parent] == expected and times[parent] <= times[kind], f"Stale {parent} in {kind}")
        records[kind] = doc


def _intent(spec, plan, ledger, design):
    medium = spec["medium"]
    _require(plan["medium"] == design["medium"] == medium
             and plan["limits"] == spec["limits"] and plan["stages"] == list(STAGES),
             "Changed task, budget or stages")
    _require(set(plan["capabilities"]) == set(design["capabilities"]) == CAPABILITIES[medium],
             "Adapter capabilities differ from the approved medium")
    clauses = _index(ledger["brief_clauses"])
    essential = {c["audience_task"] for c in clauses.values() if c["priority"] == "essential"}
    _require(clauses.keys() == set(plan["task_clauses"]) and essential == {spec["purpose"]}
             and all(c["audience"] == spec["audience"] for c in clauses.values()), "Changed approved task")
    decisions = _index(ledger["decisions"])
    _require(decisions.keys() == set(design["decision_ids"]), "Unknown or omitted design decision")
    layers = _index(spec["layers"])
    covered = set()
    for row in decisions.values():
        _require(set(row["clause_ids"]) <= clauses.keys() and row["subject_ref"] in layers
                 and row["sources"] == [layers[row["subject_ref"]]["source_id"]], "Dangling intent link")
        _require(row["selected"] in row["choices"] and row["selected"] == spec["style"]["profile_id"]
                 and not row["requires_reapproval"] and row["exception"] is None, "New approval required")
        covered.update(row["clause_ids"])
    _require(covered == clauses.keys(), "Unaddressed task clause")


def _source(spec, manifest, pinned):
    actual = pinned["source"]
    approved = {k: actual[k] for k in ("id", "uri", "license", "snapshot", "sha256")}
    approved["permitted_use"] = "local-synthetic-test"
    _require(manifest["sources"] == [approved] and manifest["lineage"] == [actual["id"]]
             and manifest["crs"] == pinned["crs"] and manifest["extent"] == pinned["extent"]
             and manifest["required_features"] == pinned["features"]
             and manifest["uncertainty_m"] == spec["geography"]["tolerance_m"]
             and manifest["transformations"] == ["EPSG:3395" if spec["medium"] == "print" else "EPSG:3857"],
             "Unknown source, feature, rights or coordinate basis")


def _design(spec, catalog, profile, design):
    medium = spec["medium"]
    print_map = medium == "print"
    assets = _index(catalog["assets"])
    _require(set(profile["reference_hashes"]) == {a["sha256"] for a in assets.values()}
             and all(a["scale"] in profile["scales"] and a["genre"] == profile["genre"]
                     for a in assets.values()), "Unbound reference")
    palette = _index(profile["palette"])
    _index(profile["palette"], "order")
    _require({k: v["color"] for k, v in palette.items()} == spec["style"]["palette"]
             and profile["profile_id"] == spec["style"]["profile_id"]
             and profile["revision"] == design["profile_revision"] and profile["encoding"] == "nominal"
             and (not print_map or design["scale"] == 12500)
             and medium in profile["media"] and design["scale"] in profile["scales"]
             and design["extent"] == spec["geography"]["extent"]
             and design["layout"] in profile["layouts"]
             and design["layout"] == ("spread" if print_map else "viewport")
             and profile["typography"]["unit"] == ("pt" if print_map else "px"),
             "Style, scale or layout differs from approved input")
    _require("redundant-symbols" in design["accessibility"]
             and (print_map or "keyboard" in design["accessibility"]), "Accessibility requirement missing")
    symbols = _index(profile["symbols"])
    _require(all(s["color_id"] in palette for s in symbols.values()), "Unbound palette role")
    layers, styles, mapping = (_index(record["layers"]) for record in (spec, profile, design))
    _require(layers.keys() == styles.keys() == mapping.keys() == set(design["legend"]), "Incomplete layer set")
    for key, layer in layers.items():
        style, mapped = styles[key], mapping[key]
        symbol = symbols.get(mapped["symbol_id"])
        _require(mapped["role"] == style["role"] == layer["role"]
                 and mapped["source_id"] == layer["source_id"]
                 and style["visible"] == mapped["visible"] and (mapped["visible"] or not layer["required"])
                 and symbol and symbol["shape"] == "line" and symbol["color_id"] == "forest"
                 and palette[symbol["color_id"]]["role"] == layer["role"]
                 and mapped["generalization_m"] <= profile["generalization_limit_m"]
                 and mapped["generalization_m"] <= spec["geography"]["tolerance_m"], "Invalid route encoding")


def _files(root: Path, rows):
    """Only open declared regular files via an already trusted directory, without following links."""
    declared = _index(rows, "path")
    _require(len({k.casefold() for k in declared}) == len(declared), "Ambiguous file names")
    _require(root.is_dir() and not root.is_symlink(), "Invalid artifact directory")
    files = set()
    for path in root.rglob("*"):
        _require(not path.is_symlink(), "Linked artifact")
        if not path.is_dir():
            files.add(path.relative_to(root).as_posix())
    _require(files == declared.keys(), "Missing or unexpected payload")
    flags = os.O_RDONLY | os.O_NOFOLLOW
    for name, row in declared.items():
        *subdirs, leaf = name.split("/")
        fd = os.open(root, flags | os.O_DIRECTORY)
        try:
            for part in subdirs:
                child = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
                os.close(fd)
                fd = child
            with os.fdopen(os.open(leaf, flags | os.O_NONBLOCK, dir_fd=fd), "rb") as stream:
                _require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode) and os.fstat(stream.fileno()).st_size,
                         "Expected a nonempty regular file")
                _require(file_digest(stream, "sha256").hexdigest() == row["sha256"], "Payload changed")
        finally:
            os.close(fd)


def _candidate(spec, docs):
    candidate = docs["candidate-manifest"]
    print_map = spec["medium"] == "print"
    required = ({prefix + "map." + ext for prefix in ("", "left/", "right/")
                 for ext in ("pdf", "png", "gpkg", "qgz")} if print_map
                else {"index.html", "data.geojson", "brief.json"})
    paths = _index(candidate["artifacts"], "path")
    _require(candidate["medium"] == spec["medium"] and candidate["adapter"] == ("pyqgis" if print_map else "maplibre")
             and candidate["selection"]["design_id"] == docs["design-plan"]["id"]
             and required <= paths.keys(), "Wrong adapter, selection or missing deliverable")
    if not print_map:
        _require(all(any(p.startswith("assets/") and p.endswith(ext) for p in paths)
                     for ext in (".js", ".css")), "Incomplete offline assets")
        _require(paths["data.geojson"]["sha256"] == spec["sources"][0]["sha256"], "Changed web snapshot")
    _index(candidate["fonts"])
    tools = _index(candidate["tools"])
    _require(("qgis" if print_map else "maplibre-gl") in tools, "Missing adapter version")


def _run(spec, docs, approval):
    candidate, run = docs["candidate-manifest"], docs["run-manifest"]
    qa, review = docs["qa-report"], docs["review-decision"]
    _require(run["tools"] == candidate["tools"], "Toolchain mismatch")
    attempt = dict(attempt_id=candidate["attempt_id"], candidate_id=candidate["id"],
                   qa_id=qa["id"], review_id=review["id"])
    _require(candidate["run_id"] == run["run_id"] and run["attempts"] == [attempt], "Unbound attempt")
    _require(run["status"] == ("reviewed" if review["decision"] == "approve" else "blocked"),
             "Inconsistent run status")
    start, end = _instant(run["started_at"]), _instant(run["ended_at"])
    chronology = [datetime.fromisoformat(approval["approved_at"]), start,
                  *(_instant(docs[kind]["created_at"]) for kind in STAGES.values()), end]
    _require(chronology == sorted(chronology) and end == _instant(run["created_at"]) <= datetime.now(timezone.utc)
             and (end-start).total_seconds() <= spec["limits"]["max_runtime_seconds"], "Invalid run interval")
    _index(run["stages"], "idempotency_key")
    _require([s["stage"] for s in run["stages"]] == list(STAGES)
             and all(row["sha256"] == digest(docs[STAGES[row["stage"]]]) for row in run["stages"]),
             "Inconsistent stage journal")


SELECTION = {k: v for k, v in INPUTS.items() if k in {
    "mapplan", "intent-ledger", "source-manifest", "reference-catalog", "style-profile", "design-plan"}}
CANDIDATE = {**SELECTION, "candidate-manifest": INPUTS["candidate-manifest"]}


def check_selection(spec, approval, documents, *, root, references):
    _check_design(spec, approval, documents, SELECTION, root, references)


def check_candidate(spec, approval, documents, *, root, artifacts, references):
    _check_inputs(spec, approval, documents, CANDIDATE, root, artifacts, references)


def _check_design(spec, approval, documents, inventory, root, references):
    pinned, raw = snapshot(spec, root)
    _require(approval["spec_sha256"] == digest(spec) and approval["source_sha256"] == digest(pinned),
             "Stale approval linkage")
    if has_atlas_records(spec):
        from .atlas_records import fields, label_font
        _require("review-decision" not in inventory, "The atlas profile ends at independent QA")
        _graph(spec, approval, documents, inventory, atlas=True)
        for kind, expected in fields(spec, pinned, raw, label_font=label_font(documents["style-profile"])).items():
            _require(digest({k: documents[kind][k] for k in expected}) == digest(expected),
                     f"Changed atlas selection in {kind}")
        _files(references, documents["reference-catalog"]["assets"])
        return
    _require(pinned.get("crs") == "EPSG:4326" and spec["style"]["profile_id"] == "river-muted-v1",
             "S9 supports the Meridian Reach test pair only")
    _graph(spec, approval, documents, inventory)
    catalog, profile = documents["reference-catalog"], documents["style-profile"]
    _source(spec, documents["source-manifest"], pinned)
    _intent(spec, documents["mapplan"], documents["intent-ledger"], documents["design-plan"])
    _design(spec, catalog, profile, documents["design-plan"])
    _files(references, catalog["assets"])


def _check_inputs(spec, approval, documents, inventory, root, artifacts, references):
    _check_design(spec, approval, documents, inventory, root, references)
    _files(artifacts, documents["candidate-manifest"]["artifacts"])
    if has_atlas_records(spec):
        from .atlas_records import check_artifacts
        check_artifacts(spec, documents, artifacts)
    else:
        _candidate(spec, documents)


def check_pending(spec, approval, documents, *, original, root: Path, artifacts: Path, references: Path):
    """Inspect a verified benchmark copy through QA only. Never a substitute for check_bundle."""
    pending = {k: v for k, v in INPUTS.items() if k not in ("review-decision", "run-manifest")}
    _check_inputs(spec, approval, documents, pending, root, artifacts, references)
    qa = documents["qa-report"]
    _require(qa == pending_report(spec, documents["candidate-manifest"], original, created_at=qa["created_at"]),
             "Pending observations differ from the original job")
    _require(qa["candidate_hash"] == digest(documents["candidate-manifest"])
             and any(c["verdict"] == "unverified" and c["id"] == "VIS-01" for c in qa["checks"]),
             "Expected a candidate with visual review outstanding")


def check_bundle(spec, approval, documents, *, authority, evidence: Evidence, artifacts: Path, references: Path):
    """Check consistency only. Caller supplies the trusted registry, pins and local directories."""
    if not authority.verify(spec, approval):
        raise ValueError("Approval does not match the draft and source registry")
    _check_inputs(spec, approval, documents, INPUTS, authority.root, artifacts, references)
    candidate, qa, review = (documents[k] for k in ("candidate-manifest", "qa-report", "review-decision"))
    _require(evidence.scope == review["scope"] and digest(documents["style-profile"]) == evidence.registry_hash
             and digest(candidate) == evidence.candidate_hash
             and digest(documents["run-manifest"]) == evidence.run_hash, "Missing or stale journal/registry pins")
    _run(spec, documents, approval)
    check_review(spec, candidate, qa, review, trusted_qa_hash=evidence.qa_hash,
                 trusted_review_hash=evidence.review_hash)
