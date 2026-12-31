"""Records of what agents said and chose in a job. Reads saved advice, never calls a model."""
import json

from .contracts import digest, validate
from .data.atlas import CATALOG, is_planned
from .intake.bridge import resolve

MOVES = ("alternates", "leaders")


def eligible(spec):
    """Synthetic print maps from the planner, without the detached stream experiments."""
    if not is_planned(spec) or not spec["synthetic"] or spec["medium"] != "print":
        return False
    answers = resolve(spec)["answers"]
    return answers["geography"]["source"] in CATALOG and not any(
        answers.get(key) for key in ("stream_review", "crossing_insets", "paired_insets"))


def budget(spec):
    limits = spec["limits"]
    return min(2, limits["max_repairs_per_stage"], limits["max_repairs_total"])


def available(history):
    """Each placement can be tried once."""
    used = [item["placement"] for item in history]
    return [move for move in MOVES if move not in used]


def can_choose(spec, report, history):
    from .workflow import gate
    return gate(spec, report) == "repair" and len(history) < budget(spec) and bool(available(history))


def read(folder, name):
    return json.loads((folder / f"{name}.json").read_bytes())


def _turn(entry, granted):
    """Summarize one saved exchange after checking that it belongs to an approved agent."""
    request, model = entry["request"], entry["model"]
    if (request["role"] not in granted or model.get("name") != granted[request["role"]]["model"]
            or entry["request_sha256"] != digest(request) or entry["answer_sha256"] != digest(entry["answer"])):
        raise ValueError("Advice does not come from an approved agent")
    return dict(role=request["role"], sheet=request["input"].get("sheet"),
                model={key: model.get(key) for key in ("provider", "name", "revision")},
                prompt_sha256=digest(request["instructions"]), input_sha256=digest(request["input"]),
                image_sha256=request["image_sha256"], request_sha256=entry["request_sha256"],
                answer_sha256=entry["answer_sha256"], cost_usd=0)


def manifest(spec, grant, inputs, history, critique, choice):
    """Rebuild the record from the saved advice, so a stored one can be compared with it."""
    from .workflow import gate
    run, report = read(inputs["render"], "run"), read(inputs["evaluate"], "evaluation")
    result = gate(spec, report)
    turns = [_turn(entry, grant["agents"]) for entry in [*critique, *choice]]
    sheets = [f"page-{number:02}.png" for number in range(1, resolve(spec)["design"]["page_count"] + 1)]
    looked = [("critic", number, run["sha256"][name]) for number, name in enumerate(sheets, 1)]
    asked = can_choose(spec, report, history)
    if [(t["role"], t["sheet"], t["image_sha256"]) for t in turns] != [
            *(looked if result != "blocked" else []), *([("repair", None, None)] if asked else [])]:
        raise ValueError("Missing or unexpected agent turn")
    decision = choice[0]["answer"] if asked else None
    if decision and decision["action"] not in [*available(history), "stop"]:
        raise ValueError("Agent chose an unavailable action")
    if decision:
        outcome = "stopped" if decision["action"] == "stop" else "repair"
    else:
        outcome = dict(blocked="checks_blocked", review="needs_human_review", repair="repair_limit")[result]
    return validate("agents/run-manifest", dict(
        version="agents-1", spec_sha256=digest(spec), approval_sha256=digest(grant),
        run_sha256=digest(run), qa_sha256=digest(report), attempt=len(history),
        placement=history[-1]["placement"] if history else "preferred", turns=turns,
        findings=[dict(sheet=entry["request"]["input"]["sheet"], **entry["answer"]) for entry in critique],
        outcome=outcome, decision=decision, max_cost_usd=grant["max_cost_usd"], cost_usd=0))


def check(spec, grant, inputs, history):
    expected = manifest(spec, grant, inputs, history, read(inputs["critique"], "advice"),
                        read(inputs["choice"], "advice"))
    if read(inputs["choice"], "agent-run") != expected:
        raise ValueError("Agent record differs from its saved advice")
    return True


def repair(spec, report, number, *, inputs):
    """Apply the recorded choice. The fixed policy still decides whether a repair is allowed."""
    from .workflow import repair_labels
    record = read(inputs["choice"], "agent-run")
    if record["outcome"] != "repair" or repair_labels(spec, report, number) is None:
        return None
    return {"placement": record["decision"]["action"]}
