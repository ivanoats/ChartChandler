"""Worker contracts. The version saved with the job fixes the stage order and gates."""
from copy import deepcopy
from dataclasses import dataclass
from functools import partial

STAGES = {"source": "SOURCING", "design": "DESIGNING", "render": "RENDERING", "evaluate": "EVALUATING"}
SALISH_REVIEW = "public proof awaits human review"
SALISH_VERSION = "factory-0.3.1-salish-proof"
PLANNED_VERSION = "factory-0.3.1-planned"
ATTEMPT = ("render", "candidate", "evaluate", "evidence")
PENDING_VERSION = "factory-0.3.1-pending"
PENDING_STAGES = {
    "source": "SOURCING", "design": "DESIGNING", "selection": "SELECTING",
    "render": "RENDERING", "candidate": "RECORDING", "evaluate": "EVALUATING",
    "evidence": "REVIEW_PENDING",
}
AGENT_VERSION = "factory-0.3.1-agents"
VISUAL_VERSION = "factory-0.3.1-visual"
AGENT_ATTEMPT = (*ATTEMPT, "critique", "choice")
AGENT_STAGES = {**PENDING_STAGES, "critique": "CRITIQUING", "choice": "CHOOSING"}


class Blocked(ValueError):
    """Permanent policy or input failure."""


@dataclass(frozen=True)
class WorkerPolicy:
    pipeline: dict[str, str]
    attempt: tuple[str, ...]
    recording: bool
    allows_repair: bool
    agents: bool = False

    @property
    def archives(self) -> bool:
        """Replay complete evidence before applying an archived override."""
        return self.recording and self.allows_repair

    def validate_adapters(self, stages, verify_evidence, repair):
        if not self.recording:
            return
        if (not callable(verify_evidence) or set(stages) != self.pipeline.keys()
                or not all(callable(stages[name]) for name in self.pipeline)):
            raise Blocked("missing or unexpected evidence adapter")
        if self.archives and not callable(repair):
            raise Blocked("missing placement policy")

    def validate_checkpoints(self, done, pending, repairs, limits):
        if not self.recording:
            return
        order = list(self.pipeline)
        if self.archives:
            archived = sum(name.startswith("evaluate-") for name in done)
            if archived > min(2, repairs.get("render", 0), limits["max_repairs_per_stage"],
                              limits["max_repairs_total"]):
                raise Blocked("invalid archived repair count")
            start = order.index(self.attempt[0])
            order[start:start] = [f"{stage}-{i}" for i in range(archived) for stage in self.attempt]
            if archived and len(done) < len(order) - len(self.attempt):
                raise Blocked("incomplete repair archive")
        if list(done) != order[:len(done)] or (pending and len(done) == len(order)):
            raise Blocked("invalid evidence checkpoint order")

    def callback(self, stage, callback, history):
        if stage == "render" and history:
            return partial(callback, repair=deepcopy(history[-1]["overrides"]))
        if self.agents and stage in ("critique", "choice"):
            return partial(callback, history=[deepcopy(h["overrides"]) for h in history])
        return callback

    def verify(self, verify_evidence, spec, folders, history):
        if self.agents:
            return verify_evidence(spec, dict(folders), history=[deepcopy(h["overrides"]) for h in history]) is True
        return verify_evidence(spec, dict(folders)) is True

    def correction(self, repair, folders):
        return partial(repair, inputs=dict(folders)) if self.agents else repair


CLASSIC = WorkerPolicy(STAGES, ("render", "evaluate"), recording=False, allows_repair=True)
EVIDENCE = {
    SALISH_VERSION: WorkerPolicy(STAGES, ("render", "evaluate"), recording=True, allows_repair=False),
    PENDING_VERSION: WorkerPolicy(PENDING_STAGES, ATTEMPT, recording=True, allows_repair=False),
    PLANNED_VERSION: WorkerPolicy(PENDING_STAGES, ATTEMPT, recording=True, allows_repair=True),
    VISUAL_VERSION: WorkerPolicy(AGENT_STAGES, AGENT_ATTEMPT, recording=True, allows_repair=True, agents=True),
    AGENT_VERSION: WorkerPolicy(AGENT_STAGES, AGENT_ATTEMPT, recording=True, allows_repair=True, agents=True),
}
# Preserve the closed set of reviewable jobs for the independent ledger reader.
PLANNED = {version: (policy.pipeline, policy.attempt) for version, policy in EVIDENCE.items() if policy.archives}


def for_version(version: str) -> WorkerPolicy:
    # The low-level Runner permits custom adapter versions, including "0.1".
    # Factory.work separately checks its closed list of approved contract IDs.
    return EVIDENCE.get(version, CLASSIC)
