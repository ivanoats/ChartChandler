"""Agent stages for the job worker. Each answer is saved in the job before anything uses it."""
from time import monotonic

from ..agent_records import available, can_choose, manifest, read
from ..contracts import digest, save
from ..runner import checkpoint, time_left
from ..workflow import gate
from .answers import Saved
from .proof import choose_move, inspect_sheets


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

        def scope(inputs, history):
            # The same scope as a detached proof, so its saved answers fit this job.
            sheets = {name: sha for name, sha in read(inputs["render"], "run")["sha256"].items()
                      if name.endswith(".png")}
            return dict(approval=digest(decision["grant"]["approval"]), attempt=len(history), sheets=sheets)

        def critique(spec, inputs, output, *, history):
            log = []
            if gate(spec, read(inputs["evaluate"], "evaluation")) != "blocked":
                inspect_sheets(critic, spec, inputs["render"], log, monotonic() + time_left(),
                               scope(inputs, history), before=checkpoint)
            save(output / "advice.json", log)

        def choice(spec, inputs, output, *, history):
            log = []
            report = read(inputs["evaluate"], "evaluation")
            seen = read(inputs["critique"], "advice")
            if can_choose(spec, report, history):
                findings = [dict(sheet=e["request"]["input"]["sheet"], **e["answer"]) for e in seen]
                current = history[-1]["placement"] if history else "preferred"
                choose_move(producer, spec, findings, current, available(history), report, log,
                            monotonic() + time_left(), scope(inputs, history))
            save(output / "advice.json", log)
            save(output / "agent-run.json", manifest(spec, decision["grant"], inputs, history, seen, log))

        return dict(critique=critique, choice=choice)
