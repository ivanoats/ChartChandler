"""Agent stages for the job worker. Each answer is saved in the job before anything uses it."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from ..agent_records import available, can_choose, eligible, inspections, manifest, read, visual_choice, visual_scope
from ..contracts import digest, save
from ..runner import checkpoint, time_left
from ..workflow import gate, stages
from .answers import Replay, Saved
from .models import ask, remaining
from .proof import choose_move, inspect_sheets


def _visual_stage(model, grant, spec, inputs, history, deadline, *, critique=None, before=checkpoint, set_sheet=None):
    log = []
    run = read(inputs["render"], "run")
    scope = visual_scope(grant, history, run)
    report = read(inputs["evaluate"], "evaluation")
    if critique is None:
        for question in inspections(spec, report):
            before()
            sheet = question[2]["sheet"]
            if set_sheet is not None:
                set_sheet(sheet, inputs["render"] / "atlas.pdf")
            image = (inputs["render"] / f"page-{sheet:02}.png").read_bytes()
            ask(model, *question, log, deadline, image, scope=scope)
    else:
        _, question = visual_choice(spec, report, history, critique)
        if question:
            before()
            ask(model, *question, log, deadline, scope=scope)
    return log


class Team:
    """The two agents that a job may use. Pass it to Factory.work()."""
    def __init__(self, critic, repair):
        # Every approval has a zero limit, so an adapter must declare that it is free.
        if any(getattr(model, "cost_usd", None) != 0 for model in (critic, repair)):
            raise ValueError("Jobs only accept agents that cost nothing")
        self.critic, self.repair = critic, repair

    def stages(self, decision, folder):
        """The worker fills in decision["grant"] each time it checks the approval."""
        critic, producer = (Saved(model, folder / "answers") for model in (self.critic, self.repair))

        def require_replay():
            if type(self.critic) is not Replay or type(self.repair) is not Replay:
                raise ValueError("Visual jobs require saved answers for both roles")

        def scope(inputs, history):
            # The same scope as a detached proof, so its saved answers fit this job.
            sheets = {name: sha for name, sha in read(inputs["render"], "run")["sha256"].items()
                      if name.endswith(".png")}
            return dict(approval=digest(decision["grant"]["approval"]), attempt=len(history), sheets=sheets)

        def critique(spec, inputs, output, *, history):
            log = []
            if decision["grant"]["version"] == "agents-2":
                require_replay()
                log = _visual_stage(critic, decision["grant"], spec, inputs, history, monotonic() + time_left())
            elif gate(spec, read(inputs["evaluate"], "evaluation")) != "blocked":
                inspect_sheets(critic, spec, inputs["render"], log, monotonic() + time_left(),
                               scope(inputs, history), before=checkpoint)
            save(output / "advice.json", log)

        def choice(spec, inputs, output, *, history):
            log = []
            report = read(inputs["evaluate"], "evaluation")
            seen = read(inputs["critique"], "advice")
            if decision["grant"]["version"] == "agents-2":
                require_replay()
                log = _visual_stage(producer, decision["grant"], spec, inputs, history,
                                    monotonic() + time_left(), critique=seen)
            elif can_choose(spec, report, history):
                findings = [dict(sheet=e["request"]["input"]["sheet"], **e["answer"]) for e in seen]
                current = history[-1]["placement"] if history else "preferred"
                choose_move(producer, spec, findings, current, available(history), report, log,
                            monotonic() + time_left(), scope(inputs, history))
            save(output / "advice.json", log)
            save(output / "agent-run.json", manifest(spec, decision["grant"], inputs, history, seen, log))

        return dict(critique=critique, choice=choice)


class _Script:
    """A named test double. It can never impersonate the user's chosen model."""
    cost_usd = 0

    def __init__(self, script):
        if (not isinstance(script, dict) or set(script) != {"critic", "repair"}
                or any(not isinstance(values, list) for values in script.values())):
            raise ValueError("Expected arrays of scripted critic and repair answers")
        self.revision = digest(script)
        self.answers = {role: list(values) for role, values in script.items()}

    def answer(self, request, png, deadline):
        role = request["role"]
        if not self.answers[role]:
            raise ValueError(f"Missing scripted {role} answer")
        return (dict(provider="synthetic-rehearsal", name=f"scripted-{role}", revision=self.revision),
                self.answers[role].pop(0))


def rehearse(factory, grant_id, output, script):
    """Render privately to bind a test script to the real pixels and approved job inputs."""
    grant = factory.authority.load(grant_id)
    if (grant["version"] != "agents-2"
            or any(grant["agents"][role]["model"] != f"scripted-{role}" for role in ("critic", "repair"))):
        raise ValueError("Rehearsal requires a visual grant for scripted-critic and scripted-repair")
    model = _Script(script)
    count = _collect(factory, grant, output, model, resume=False)
    if any(model.answers.values()):
        raise ValueError("Unexpected extra scripted answers")
    return dict(provider="synthetic-rehearsal", answers=count, script_sha256=model.revision, cost_usd=0)


def _collect(factory, grant, output, model, *, resume):
    """Prepare replay inputs only. Maps and intermediate checks never enter the ledger."""
    from ..agent_records import repair

    draft = factory.store.get(grant["approval"]["draft_id"])
    if not draft:
        raise ValueError("Missing approved draft")
    spec = draft["spec"]
    deadline = monotonic() + spec["limits"]["max_runtime_seconds"]

    def check():
        remaining(deadline)
        if not eligible(spec) or not factory.authority.verify_agents(spec, grant):
            raise ValueError("Missing or invalid visual approval")

    check()
    if output.is_symlink():
        raise ValueError("Expected a local answer directory")
    output.mkdir(mode=0o700, exist_ok=resume)
    saved = Saved(model, output)
    callbacks = stages(dict(hash=digest(grant["approval"])))
    history = []
    count = 0
    with TemporaryDirectory() as tmp:
        inputs = {}
        for stage in ("source", "design"):
            inputs[stage] = Path(tmp) / stage
            inputs[stage].mkdir()
            callbacks[stage](spec, inputs, inputs[stage])
        while True:
            check()
            for stage in ("render", "evaluate", "choice"):
                inputs[stage] = Path(tmp) / f"{stage}-{len(history)}"
                inputs[stage].mkdir()
            callbacks["render"](spec, inputs, inputs["render"], repair=history[-1] if history else None)
            report = callbacks["evaluate"](spec, inputs, inputs["evaluate"])
            save(inputs["evaluate"] / "evaluation.json", report)
            seen = _visual_stage(saved, grant, spec, inputs, history, deadline, before=check,
                                 set_sheet=getattr(model, "set_sheet", None))
            log = _visual_stage(saved, grant, spec, inputs, history, deadline, critique=seen, before=check)
            count += len(seen) + len(log)
            record = manifest(spec, grant, inputs, history, seen, log)
            save(inputs["choice"] / "advice.json", log)
            save(inputs["choice"] / "agent-run.json", record)
            move = repair(spec, report, len(history) + 1, inputs=inputs)
            if move is None:
                break
            history.append(move)
        check()
    return count
