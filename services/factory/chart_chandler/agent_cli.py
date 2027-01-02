"""Operator commands for bounded, local cartographic advice."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .contracts import canonical
from .intake.request import read_requirements


def register(commands):
    for cmd, help_text in (("agent-brief", "Draft requirements from a short synthetic paragraph"),
                           ("agent-design", "Compare print designs for a confirmed proposal")):
        parser = commands.add_parser(cmd, help=help_text, allow_abbrev=False)
        parser.add_argument("file", type=Path)
        parser.add_argument("--answers", type=Path)
        parser.add_argument("--output", type=Path, required=True)
        if cmd == "agent-design":
            parser.add_argument("--explore", action="store_true",
                                help="Offer task-specific print alternatives and a PDF specimen sheet")
    plan = commands.add_parser("agent-budget", help="Propose models and a USD ceiling per map job", allow_abbrev=False)
    plan.add_argument("id", help="Draft approval ID")
    plan.add_argument("--critic-model", help="Default rehearsal uses scripted-critic")
    plan.add_argument("--repair-model", help="Default rehearsal uses scripted-repair")
    plan.add_argument("--design", type=Path, help="Design offer for the approved MapSpec")
    plan.add_argument("--max-cost-usd", type=int, help="0 for replay. Named models default to 3 USD per map job for planning only.")
    grant = commands.add_parser("agent-confirm", help="Confirm models and budget. Only $0 replay can run.",
                                allow_abbrev=False)
    grant.add_argument("file", type=Path)
    grant.add_argument("--sha256", required=True)
    grant.add_argument("--reviewer", required=True)
    grant.add_argument("--design", type=Path)
    grant.add_argument("--confirm-user-approval", required=True, action="store_true")
    rehearse = commands.add_parser("agent-rehearse", help="Record a synthetic script without calling a model")
    rehearse.add_argument("id", help="Visual grant ID")
    rehearse.add_argument("file", type=Path)
    rehearse.add_argument("--output", type=Path, required=True)
    compare = commands.add_parser("agent-compare", help="Measure E3 differences in rendered design options")
    compare.add_argument("design", type=Path)
    compare.add_argument("jobs", nargs="+")
    summary = commands.add_parser("agent-summary", help="Inspect attempts after independent first impressions")
    summary.add_argument("id", help="Job ID")


def _read(path, limit=65536):
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError(f"Expected a local file up to {limit} bytes")
    with path.open("rb") as stream:
        return stream.read(limit+1)


def _write(path, value):
    data = canonical(value) + b"\n"
    if path.exists() and _read(path) == data:
        return
    with path.open("xb") as stream:
        stream.write(data)


def _board(directory, record):
    from .renderers.print.design_board import write
    target = directory / "comparison.pdf"
    with TemporaryDirectory(dir=directory) as folder:
        temp = Path(folder) / target.name
        write(record, temp)
        try:
            os.link(temp, target)
        except FileExistsError:
            if (target.is_symlink() or not target.is_file() or target.stat().st_size != temp.stat().st_size
                    or target.read_bytes() != temp.read_bytes()):
                raise ValueError("Comparison sheet changed. Choose a new output folder.") from None


def prepare(args):
    from .agents import brief, design
    directory = args.output
    directory.mkdir(mode=0o700, exist_ok=True)
    answers = directory / "answers"
    if args.command == "agent-brief":
        result = brief.draft(_read(args.file, 8192).decode(), answers, replay=args.answers)
        _write(directory / "brief.json", result)
        if result["status"] == "draft":
            _write(directory / "requirements.json", result["requirements"])
        return result
    result = design.offer(read_requirements(_read(args.file)), answers, replay=args.answers, explore=args.explore)
    _write(directory / "designs.json", result)
    for index, option in enumerate(result["options"], 1):
        _write(directory / f"option-{index}.mapspec.json", option["spec"])
    if args.explore:
        _board(directory, result)
    return {**result, "options": [{k: v for k, v in row.items() if k != "spec"} for row in result["options"]]}


def run(factory, args):
    from . import agent_records
    from .agents import budget
    if args.command == "agent-rehearse":
        from .agents.job import rehearse
        return rehearse(factory, args.id, args.output, read_requirements(_read(args.file)))
    if args.command == "agent-summary":
        return agent_records.summary(factory, args.id)
    design = read_requirements(_read(args.design)) if args.design else None
    if args.command == "agent-compare":
        from .agents.design import compare
        return compare(factory, design, args.jobs)
    if args.command == "agent-budget":
        if args.critic_model is None and args.repair_model is None:
            if args.max_cost_usd not in (None, 0):
                raise ValueError("Name both models for a positive budget proposal")
            return budget.propose(factory, args.id, "scripted-critic", "scripted-repair", 0, design=design)
        cap = budget.PRESETS[0] if args.max_cost_usd is None else args.max_cost_usd
        return budget.propose(factory, args.id, args.critic_model, args.repair_model, cap, design=design)
    return budget.confirm(factory, read_requirements(_read(args.file)), args.sha256, args.reviewer, design=design)
