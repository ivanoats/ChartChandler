"""Evidence for the registered atlas profile of v0.3. Inputs remain frozen MapSpecs."""
from hashlib import sha256
import json

from .intake.bridge import reviewed_binding

from .contracts import canonical, digest, validate
from .data import LICENSE
from .design.planned import plan_for
from .renderers.print.editions import font_names, local_font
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
    answers = binding["answers"] if binding else {}
    edition = answers.get("edition")
    face = font_names(edition)["Strong"] if edition else label_font
    if answers.get("pipeline") == "press":
        from .renderers.print import press
        face = press.font_names(edition)["Strong"]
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
    if answers.get("symbols") == "diamond":
        for symbol in symbols:
            if symbol["id"] == "stop":
                symbol["shape"] = "diamond"
            elif symbol["id"] == "contour":
                symbol["shape"] = "dashed-line"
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
        choices = [
            ("sheets", str(binding["page_count"]), assumptions[-1]),
            ("labels", str(binding["label_pt"]), "Preserve approved type size through placement repairs."),
            ("woodland", "hatch" if binding["hatch"] else "tint", "Use the reviewed woodland treatment."),
        ]
        if edition:
            choices.append(("edition", edition, "Retain the approved type, casing and stop treatment across all sheets."))
        if "composition" in binding["answers"]:
            choices.append(("composition", binding["answers"]["composition"],
                            "Keep the map position, marginalia and line treatment through repair."))
        if "pipeline" in answers:
            choices.extend([
                ("pipeline", answers["pipeline"], "Retain the approved vector renderer and font metrics."),
                ("inks", answers["inks"], "Keep the approved palette for the reader's reproduction needs."),
                ("symbols", answers["symbols"], "Match stop shapes and contour treatment to the legend."),
            ])
        for key, selected, reason in choices:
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
            typography=dict(family=face, size=binding["label_pt"] if binding else 11, unit="pt" if printed else "svg-unit"),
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


def fonts(medium, family=LABEL, pipeline=None):
    """Resolve the frozen pilot edition, the earlier system set or the bundled atlas set."""
    if pipeline == "press":
        from .renderers.print import press
        return [dict(id=name, revision="PDF standard 14, viewer supplied")
                for name in dict.fromkeys(press.font_names(family).values())]
    if family == SYSTEM_LABEL:
        return _system_fonts(medium)
    if family != LABEL:
        return _system_fonts(medium, family)
    faces = [dict(id=name, revision="sha256:" + value) for name, value in FACES.values()]
    if medium == "print":
        return faces
    # The page embeds the label typeface. Its headings and controls use whatever the reader has.
    return [f for f in faces if f["id"] == FACES["Strong"][0]] + [
        dict(id=name, revision="browser fallback, unpinned") for name in ("Georgia", "Avenir-Next")]


def _system_fonts(medium, edition=None):
    if medium == "web":
        return [dict(id=name, revision="browser fallback, unpinned")
                for name in ("Arial", "Georgia", "Avenir-Next")]
    names = dict.fromkeys(font_names(edition).values()) if edition else ("Arial", "Arial Bold", "Georgia")
    return [dict(id=name.replace(" ", "-"), revision="sha256:" + sha256(local_font(name).read_bytes()).hexdigest())
            for name in names]


def _answers(spec):
    from .data.atlas import is_planned
    return reviewed_binding(spec)["answers"] if is_planned(spec) else {}


def adapter(spec):
    return _answers(spec).get("pipeline", "reportlab") if spec["medium"] == "print" else "svg"


def spec_fonts(spec, family=LABEL):
    answers = _answers(spec)
    return fonts(spec["medium"], answers.get("edition", family), answers.get("pipeline"))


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
    engine = adapter(spec)
    required = {"pypdf", "pillow", "press" if engine == "press" else "reportlab"}
    answers = _answers(spec)
    versions = run["versions"]
    for key in ("preparation", "lettering", "rasterizer"):
        if versions.get(key) != answers.get(key):
            raise ValueError("Candidate processing differs from approved stages")
    if answers.get("rasterizer") == "poppler":
        from .renderers.print.poppler import identity
        if "pypdfium2" in versions or not identity().items() <= versions.items():
            raise ValueError("Incorrect Poppler evidence")
    else:
        required.add("pypdfium2")
        if {"pdftoppm", "pdftoppm_sha256"} & versions.keys():
            raise ValueError("Unexpected Poppler evidence")
    if (item["adapter"] != engine or item["medium"] != spec["medium"]
            or item["selection"]["design_id"] != docs["design-plan"]["id"]
            or item["selection"]["reason"] != spec["medium_rationale"]
            or versions.get("fonts") != (None if family == SYSTEM_LABEL or "edition" in answers else FONT_SET)
            or item["fonts"] != spec_fonts(spec, family) or item["render_seed"] or item["exploration_seed"]
            or not required.issubset(run["versions"])
            or ("press" in run["versions"]) != (engine == "press")
            or (engine == "press" and "reportlab" in run["versions"])
            or item["tools"] != [dict(id=k, revision=v) for k, v in sorted(run["versions"].items())]
            or set(paths) != names or set(run["sha256"]) != names - {"run.json"}
            or any(paths[k] != v for k, v in run["sha256"].items())
            or paths["data.geojson"] != spec["sources"][0]["sha256"]
            or digest(json.loads((artifacts/"atlas.json").read_bytes())) != digest(atlas)):
        raise ValueError("Candidate differs from approved atlas, tools or deliverables")
