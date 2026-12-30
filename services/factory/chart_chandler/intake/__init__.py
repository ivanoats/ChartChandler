"""Deterministic interview. The original answers remain separate from MapPlan."""
from copy import deepcopy

from ..design import PROFILES

TASKS = {
    "publish": ("print", "A fixed page preserves page dimensions, scale and margins. Readers cannot zoom into extra detail."),
    "illustrate": ("graphic", "One annotated view can explain the subject. It cannot answer new spatial queries."),
    "explore": ("web", "Readers can pan, zoom and inspect features. On-screen scale changes with the view."),
    "edit": ("gis", "Editable layers retain feature identities and attributes. Editors need compatible GIS software."),
    "analyse": ("gis", "Spatial analysis needs source coordinates and attributes. A reader needs GIS tools to repeat it."),
    "workflow": ("application", "The stated workflow exceeds all four simpler formats. Application work needs separate review."),
}
OPTIONS = {
    "graphic": "Use a graphic for a single view in a slide or article.",
    "print": "Use print for a fixed page and physical scale.",
    "web": "Use a web map for interactive exploration.",
    "gis": "Use editable GIS layers for analysis or revision.",
}
QUESTIONS = {
    "purpose": "What question should the map help someone answer?",
    "audience": "Who will use it and in what setting?",
    "extent": "Which places and boundaries need to be visible?",
    "currency": "How current must the information be?",
    "rights": "Which sources may we use, and what permissions and attribution apply?",
    "accessibility": "What do readers need to see, hear or operate the map?",
    "delivery": "Where will readers encounter the finished map?",
    "style": "What should stand out, and which visual qualities would suit the audience?",
}


def _answered(value):
    return isinstance(value, str) and value.strip().casefold() not in {
        "", "?", "unknown", "pending", "unsure", "tbd", "undecided"
    }


def _layers(value):
    return isinstance(value, list) and all(_answered(item) for item in value)


def revise(answers: dict, changes: dict) -> dict:
    """Return a new interview revision without carrying approval fields forward."""
    return deepcopy({k: v for k, v in (answers | changes).items()
                     if k not in {"status", "approval", "approved"}})


def interview(answers: dict) -> dict:
    """Propose the simplest medium for one primary task. Questions block a complete brief."""
    if not isinstance(answers, dict):
        raise ValueError("Expected an object containing interview answers")
    questions = [prompt for name, prompt in QUESTIONS.items() if not _answered(answers.get(name))]
    task = answers.get("task")
    if isinstance(task, list) and len(task) == 1:
        task = task[0]
    if task == "analyze":
        task = "analyse"
    if not isinstance(task, str) or task not in TASKS:
        questions.insert(0, "What should people do first — read a page, understand one view, explore, edit, analyse or complete a workflow?")
        medium, reason = None, "The primary task is unclear. Choose one first or split independent outputs into separate briefs."
    else:
        medium, reason = TASKS[task]
        if medium == "application":
            constraints = answers.get("workflow_constraints")
            if not isinstance(constraints, dict) or any(not _answered(constraints.get(k)) for k in OPTIONS):
                questions.append("Which essential steps cannot be completed with a graphic, a printed page, a web map or editable layers?")
                medium, reason = None, "A custom application needs a documented reason to rule out each simpler option."
        elif medium == "print" and not _answered(answers.get("page")):
            questions.append("What page size, binding edge and safe margins does the publisher require?")
        elif medium == "web" and not _answered(answers.get("interaction")):
            questions.append("What should readers be able to find or compare using touch or a keyboard?")
        elif medium == "gis" and not _answered(answers.get("attributes")):
            questions.append("Which attributes and units need to survive editing or analysis?")

    essential, omit = answers.get("essential_layers"), answers.get("omissions")
    if not _layers(essential) or not essential:
        questions.append("Which features are essential to the task?")
    if not _layers(omit):
        questions.append("Which details should we leave out? An empty list means none.")
    elif _layers(essential) and ({v.strip().casefold() for v in essential} & {v.strip().casefold() for v in omit}):
        questions.append("A feature is both required and omitted. Which instruction should apply?")
    cost = answers.get("max_cost_usd")
    if isinstance(cost, bool) or cost != 0:
        questions.append("Can this brief be completed locally with a budget of zero dollars?")
    return {
        "version": "0.1", "medium": medium, "rationale": reason,
        "questions": questions, "status": "draft",
        "alternatives": [text for name, text in OPTIONS.items() if name != medium],
        "profiles": [f"{name} — {description}" for name, description in PROFILES.items()],
    }


def propose(answers):
    """Plan a map from reader requirements without starting a production job."""
    from .proposal import propose as plan
    return plan(answers)
