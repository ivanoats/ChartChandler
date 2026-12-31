"""Collect replay inputs with one separately authorized, zero-cost local adapter.

The caller owns live consent and dispatch limits. The visual grant only establishes
the synthetic map and the two model names the replay worker may use.
"""
import re

from .job import _collect


def _identity(model):
    identity = {key: getattr(model, key, None) for key in ("provider", "name", "revision")}
    cost = getattr(model, "cost_usd", None)
    if type(cost) not in (int, float) or cost != 0:
        raise ValueError("Capture requires a zero-cost adapter")
    if (not all(isinstance(v, str) and v.isprintable() and v.strip() == v and 1 <= len(v) <= 120
                for v in identity.values()) or not re.fullmatch("[a-f0-9]{64}", identity["revision"])):
        raise ValueError("Expected a named provider and model with a pinned revision")
    if grounding := getattr(model, "grounding", None):
        identity["grounding"] = grounding
    return identity


class _Pinned:
    """Check identity before dispatch, before saving a reply and when reusing one."""
    def __init__(self, model):
        self.model = model
        self.identity = _identity(model)
        self.name = self.identity["name"]
        self.set_sheet = getattr(model, "set_sheet", None) if self.identity.get("grounding") else None

    def resume(self, identity):
        if (not isinstance(identity, dict) or any(identity.get(k) != v for k, v in self.identity.items())
                or identity.get("grounding") != self.identity.get("grounding")
                or _identity(self.model) != self.identity):
            raise ValueError("Capture model identity changed")

    def answer(self, request, png, deadline):
        self.resume(self.identity)
        identity, answer = self.model.answer(request, png, deadline)
        self.resume(identity)
        return identity, answer


def capture(factory, grant_id, output, model):
    """Capture or resume answers for a visual grant. Return the total including reused turns."""
    grant = factory.authority.load(grant_id)
    pinned = _Pinned(model)
    if (grant["version"] != "agents-2" or grant["max_cost_usd"] != 0
            or any(grant["agents"][role]["model"] != pinned.name for role in ("critic", "repair"))):
        raise ValueError("Expected a zero-dollar visual grant naming this model for both roles")
    count = _collect(factory, grant, output, pinned, resume=True)
    return dict(**pinned.identity, answers=count, cost_usd=0)
