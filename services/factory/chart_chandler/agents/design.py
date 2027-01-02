"""Record and replay the local print design policy through the advice interface."""
from time import monotonic

from ..contracts import canonical, digest
from ..design.offers import Explorer, Registry, binding, build
from .answers import MissingAnswer, Replay, Saved
from .models import ask


def offer(proposal, directory, *, replay=None, explore=False):
    policy = Explorer if explore else Registry
    record = build(proposal, policy)
    adapter = Replay(replay) if replay is not None else policy()
    turn = record["turn"]
    request = turn["request"]
    log = []
    try:
        ask(Saved(adapter, directory), "design", policy.prompt, request["input"], request["schema"], log,
            monotonic()+30, scope=dict(proposal_sha256=record["proposal_sha256"]))
    except MissingAnswer as error:
        raise MissingAnswer(f"No matching {policy.version} answer. Check the plan and --explore setting.") from error
    if any(canonical(turn[k]) != canonical(value) for k, value in log[0].items()):
        raise ValueError("Saved design advice differs from the registered policy")
    return record


def compare(factory, record, jobs):
    """E3 on reviewed inputs and actual sheet marks, never predicted from the palette."""
    from ..evaluate.diversity import summarize
    from ..evaluate.diversity_marks import measure
    from ..runner.review_inputs import verified

    if len(jobs) < 2:
        raise ValueError("Compare at least two jobs from this design offer")
    candidates = []
    with factory.jobs.snapshot() as db:
        for job in jobs:
            current = verified(factory, job, db)
            spec, inputs = current["spec"], current["inputs"]
            binding(record, digest(spec))
            marks = measure(spec, inputs["render"], inputs["source"])
            artifacts = current["binding"]["artifacts"]
            hashes = [artifacts[f"page-{i+1:02}.png"] for i in range(len(marks["pages"]))]
            candidates.append(dict(id=job, task=record["proposal_sha256"], hashes=hashes,
                                   geography=digest(spec["sources"]), **marks))
    return dict(advisory_only=True, **summarize(candidates))
