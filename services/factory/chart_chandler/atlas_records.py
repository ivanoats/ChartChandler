"""Evidence for the registered atlas profile of v0.3. Inputs remain frozen MapSpecs."""
from hashlib import sha256
import json
from pathlib import Path

from .contracts import canonical, digest, validate
from .data import LICENSE
from .design.planned import plan_for
from .renderers.typefaces import FACES, FONT_SET, LABEL

PROFILE = "atlas-2"
SYSTEM_LABEL = "Arial Bold"
KINDS = ("route", "stop", "road", "stream", "water", "contour", "woodland")
ROLES = {"route": "focus", "ink": "label", "land": "land", "water": "water", "stream": "water"}
CAPS = {"print": ["pdf", "png"], "web": ["offline", "pan", "zoom", "legend", "feature_details", "keyboard_access"]}


def fields(spec, source, raw, *, label_font=LABEL):
    """Resolve the approved task and projected frames, including every source feature."""
    collection = json.loads(raw)
    atlas = plan_for(spec, collection)
    medium = spec["medium"]
    printed = medium == "print"
    scale, family = atlas["pages"][0]["scale"], atlas["family"]
    binding = atlas.get("proposal")
    caps = CAPS[medium]
    style = spec["style"]
    ref = sha256(canonical(style) + b"\n").hexdigest()
    profile = style["profile_id"]
    approved = {k: v for k, v in source["source"].items() if k != "approval"}
    palette = [dict(id=k, role=ROLES.get(k, "context"), color=v, order=i)
               for i, (k, v) in enumerate(sorted(style["palette"].items()))]
    symbols = [dict(id=k, color_id="ink" if k == "stop" else k,
                    shape="circle" if k == "stop" else "fill" if k in {"water", "woodland"} else "line")
               for k in KINDS]
    kinds = {f["id"]: f["properties"]["kind"] for f in collection["features"]}
    layers, mappings = [], []
    for layer in spec["layers"]:
        key, role = layer["id"], layer["role"]
        layers.append(dict(id=key, role=role, visible=True, priority=KINDS.index(kinds[key])+1))
        mappings.append(dict(id=key, source_id=layer["source_id"], role=role, field="id", symbol_id=kinds[key],
                             visible=True, generalization_m=0, rationale=layer["purpose"]))
    decisions = [dict(id=key, clause_ids=["purpose"], subject_ref="route", choices=[value], selected=value,
                      reason=reason, sources=[approved["id"]], author_role="planner",
                      exception=None, requires_reapproval=False)
                 for key, value, reason in (("treatment", profile, spec["purpose"]),
                                             ("layout", family, spec["medium_rationale"]),
                                             ("scale", str(scale), spec["medium_rationale"]))]
    assumptions = ["Fixed synthetic inputs. No randomized rendering.", spec["medium_rationale"]]
    if binding:
        needs = ", ".join(binding["answers"]["needs"])
        assumptions.extend([f"Planning input {binding['answers_sha256']}",
                            f"Reviewed proposal {binding['proposal_sha256']}",
                            f"Reader needs: {needs}. Maximum {binding['answers']['page_budget']} sheets."])
        for key, selected, reason in (
            ("sheets", str(binding["page_count"]), assumptions[-1]),
            ("labels", str(binding["label_pt"]), "Preserve approved type size through placement repairs."),
            ("woodland", "hatch" if binding["hatch"] else "tint", "Use the reviewed woodland treatment."),
        ):
            decisions.append(dict(id=key, clause_ids=["purpose"], subject_ref="route", choices=[selected],
                                  selected=selected, reason=reason, sources=[approved["id"]], author_role="planner",
                                  exception=None, requires_reapproval=False))
    return {
        "mapplan": dict(medium=medium, task_clauses=["purpose"],
                        stages=["source", "design", "render", "evaluate", "review"],
                        limits=spec["limits"], capabilities=caps,
                        assumptions=assumptions),
        "intent-ledger": dict(brief_clauses=[dict(id="purpose", audience_task=spec["purpose"],
            audience=spec["audience"], priority="essential", evidence="Approved reading task",
            uncertainty="Synthetic geometry. No navigational use.")], decisions=decisions),
        "source-manifest": dict(contract_profile=PROFILE, sources=[dict(approved, permitted_use="local-synthetic-test")],
            crs=source["crs"], units="degrees", extent=source["extent"], required_features=source["features"],
            uncertainty_m=spec["geography"]["tolerance_m"], transformations=[atlas["crs"]], lineage=[approved["id"]]),
        "reference-catalog": dict(assets=[dict(id="route-style", path="style.json", sha256=ref,
            creator="Chart Chandler", origin="synthetic", license=LICENSE, permitted_use="local-synthetic-test",
            genre="route", scale=scale, region_or_element=spec["title"],
            positive="Emphasize the trail and label every named stop.",
            negative="Keep label backgrounds clear of trail crossings.",
            principle=style["principles"][0], exceptions=[], reviewer="Automated fixture check", revision=1)]),
        "style-profile": dict(contract_profile=PROFILE, profile_id=profile, revision=1, scales=[scale], media=[medium],
            genre="route", palette=palette, encoding="nominal",
            typography=dict(family=label_font, size=binding["label_pt"] if binding else 11, unit="pt" if printed else "svg-unit"),
            symbols=symbols, layers=layers, label_rule="collision-aware", generalization_limit_m=0,
            layouts=[family], allowed_deviations=[], license=LICENSE, reference_hashes=[ref]),
        "design-plan": dict(contract_profile=PROFILE, profile_revision=1, decision_ids=[d["id"] for d in decisions],
            medium=medium, layers=mappings, scale=scale, extent=source["extent"], layout=family, legend=list(KINDS),
            accessibility=["redundant-symbols"] + ([] if printed else ["keyboard", "text-alternative"]),
            capabilities=caps),
    }


def label_font(profile):
    """Records made before the bundled typefaces name Arial. Any other value must match the current set."""
    return SYSTEM_LABEL if profile["typography"]["family"] == SYSTEM_LABEL else LABEL


def fonts(medium, family=LABEL):
    if family == SYSTEM_LABEL:
        return _system_fonts(medium)
    faces = [dict(id=name, revision="sha256:" + value) for name, value in FACES.values()]
    if medium == "print":
        return faces
    # The page embeds the label typeface. Its headings and controls use whatever the reader has.
    return [f for f in faces if f["id"] == FACES["Strong"][0]] + [
        dict(id=name, revision="browser fallback, unpinned") for name in ("Georgia", "Avenir-Next")]


def _system_fonts(medium):
    if medium == "web":
        return [dict(id=name, revision="browser fallback, unpinned")
                for name in ("Arial", "Georgia", "Avenir-Next")]
    root = Path("/System/Library/Fonts/Supplemental")
    return [dict(id=name.replace(" ", "-"), revision="sha256:" + sha256((root/(name+".ttf")).read_bytes()).hexdigest())
            for name in ("Arial", "Arial Bold", "Georgia")]


def check_artifacts(spec, docs, artifacts):
    item = docs["candidate-manifest"]
    printed = spec["medium"] == "print"
    run = validate("run-manifest", json.loads((artifacts/"run.json").read_bytes()))
    data = (artifacts/"data.geojson").read_bytes()
    atlas = plan_for(spec, json.loads(data))
    names = {"run.json", "atlas.json", "data.geojson"}
    if printed:
        names.add("atlas.pdf")
        names.update(f"page-{n:02}.png" for n in range(1, len(atlas["pages"])+1))
    else:
        names.add("index.html")
    family = label_font(docs["style-profile"])
    paths = {a["path"]: a["sha256"] for a in item["artifacts"]}
    if (item["adapter"] != ("reportlab" if printed else "svg") or item["medium"] != spec["medium"]
            or item["selection"]["design_id"] != docs["design-plan"]["id"]
            or item["selection"]["reason"] != spec["medium_rationale"]
            or run["versions"].get("fonts") != (None if family == SYSTEM_LABEL else FONT_SET)
            or item["fonts"] != fonts(spec["medium"], family) or item["render_seed"] or item["exploration_seed"]
            or not {"reportlab", "pypdfium2", "pypdf", "pillow"}.issubset(run["versions"])
            or item["tools"] != [dict(id=k, revision=v) for k, v in sorted(run["versions"].items())]
            or set(paths) != names or set(run["sha256"]) != names - {"run.json"}
            or any(paths[k] != v for k, v in run["sha256"].items())
            or paths["data.geojson"] != spec["sources"][0]["sha256"]
            or digest(json.loads((artifacts/"atlas.json").read_bytes())) != digest(atlas)):
        raise ValueError("Candidate differs from approved atlas, tools or deliverables")
