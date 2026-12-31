"""A user reviews one combined USD ceiling for one map, across all roles and retries."""
from datetime import datetime, timezone

from ..agent_records import eligible, terms
from ..contracts import canonical, digest
from .design import binding

PRESETS = (3, 5, 8, 13, 21, 34, 55, 89, 144)


def propose(factory, approval_id, critic, repair, max_cost_usd=PRESETS[0], *, design=None):
    approval = factory.authority.load(approval_id)
    draft = factory.store.get(approval.get("draft_id", ""))
    if not draft or not factory.authority.verify(draft["spec"], approval) or not eligible(draft["spec"]):
        raise ValueError("Choose an approved synthetic print draft")
    if type(max_cost_usd) is not int or max_cost_usd < 0:
        raise ValueError("Expected a nonnegative whole USD amount per map job")
    for name in (critic, repair):
        if (not isinstance(name, str) or not 1 <= len(name) <= 120 or name != name.strip()
                or not name.isprintable()):
            raise ValueError("Name each model explicitly")
    pin = binding(design, approval["spec_sha256"]) if design is not None else None
    proposal = terms(approval, draft["spec"], critic, repair, max_cost_usd, pin)
    return dict(proposal=proposal, sha256=digest(proposal), suggested_usd=list(PRESETS))


def confirm(factory, document, expected, reviewer, *, design=None):
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("The software user must confirm the models and combined job budget")
    p = document.get("proposal") if isinstance(document, dict) else None
    if (not isinstance(p, dict) or not isinstance(p.get("approval_id"), str)
            or not isinstance(p.get("models"), dict) or set(p["models"]) != {"critic", "repair"}
            or "max_cost_usd" not in p):
        raise ValueError("Expected a model and budget proposal for an approved draft")
    fresh = propose(factory, p["approval_id"], p["models"]["critic"], p["models"]["repair"],
                    p["max_cost_usd"], design=design)
    if expected != fresh["sha256"] or canonical(document) != canonical(fresh):
        raise ValueError("The model and budget proposal changed")
    if p["max_cost_usd"]:
        # Deliberately lacks a grant id. Neither the worker nor enqueue accepts this record.
        return dict(version="budget-decision-1", executable=False, reviewer=reviewer,
                    confirmed_at=datetime.now(timezone.utc).isoformat(), **fresh)
    grant = factory.approve_agents(p["approval_id"], reviewer, **p["models"], visual=True,
                                   design=design, budget_sha256=expected)
    return dict(proposal_sha256=expected, grant=grant)
