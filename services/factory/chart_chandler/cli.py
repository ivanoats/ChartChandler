"""Local operator interface. The worker is a separate process from the API."""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from .contracts import WORKSPACE, validate
from .data.atlas import CATALOG, PROFILES, draft
from .intake import interview
from .workflow import Factory


def main():
    parser = argparse.ArgumentParser(prog="chart-chandler")
    commands = parser.add_subparsers(dest="command", required=True)
    for action, help_text in (("pilot-plan", "Inspect the frozen synthetic S13 design"),
                              ("pilot-rehearse", "Run the offline S13 software rehearsal in a new registry")):
        commands.add_parser(action, help=help_text).add_argument("--seed", type=int)
    for action, help_text in (("pilot-verify", "Check a sealed S13 rehearsal and replay its software controls"),
                              ("pilot-diversity", "Compare layouts and map marks in a new private report"),
                              ("pilot-preview", "Verify a masked run and copy one order to a neutral local directory")):
        check = commands.add_parser(action, help=help_text)
        check.add_argument("directory", type=Path)
        check.add_argument("--sha256", required=True)
        if action == "pilot-preview":
            check.add_argument("--order", type=int, required=True, choices=range(1, 5))
    for action, description in (("ai-plan", "Interpret a fictional text brief and prepare detached drafts"),
                                ("ai-proof", "Inspect and repair an approved synthetic print proof")):
        agent = commands.add_parser(action, help=description, allow_abbrev=False)
        if action == "ai-plan":
            agent.add_argument("brief", type=Path, help="UTF-8 text file or - for stdin")
        else:
            agent.add_argument("approval_id")
            agent.add_argument("--critic-model", help="Optional separate local vision model")
        provider = agent.add_mutually_exclusive_group(required=True)
        provider.add_argument("--model", help="Installed local Ollama name:tag")
        provider.add_argument("--exchange", type=Path, help="Local turn directory for external assistants")
        agent.add_argument("--output", type=Path, required=True, help="New advisory proof directory")
    proposal = commands.add_parser("propose", help="Plan from reader requirements without registering a job")
    proposal.add_argument("file", type=Path, help="Requirements JSON or - for standard input")
    proposal.add_argument("--html", type=Path, help="Create a new standalone HTML review")
    convert = commands.add_parser("proposal-drafts", help="Write one reviewable MapSpec per requested medium")
    convert.add_argument("--mapspec-version", choices=("0.1", "0.2"), default="0.2")
    convert.add_argument("file", type=Path, help="Unchanged proposal JSON or - for standard input")
    convert.add_argument("--output", type=Path, required=True, help="New local directory for the drafts")
    task = commands.add_parser("brief-draft", help="Print a registered synthetic reader task without approving it")
    if sys.argv[1:2] == ["brief-draft"]:
        from .design.briefs import CASES
        task.add_argument("case", choices=sorted(CASES))
    task.add_argument("--medium", required=True, choices=["print", "web"])
    atlas = commands.add_parser("atlas-draft", help="Write a synthetic atlas MapSpec to stdout")
    atlas.add_argument("source", choices=sorted(CATALOG))
    atlas.add_argument("--medium", required=True, choices=["print", "web"])
    atlas.add_argument("--style", choices=sorted(PROFILES), default="atlas-survey-v1")
    for command in ("interview", "draft"):
        commands.add_parser(command).add_argument("file", type=Path)
    for command in ("review", "approve", "enqueue", "work", "status", "events", "cancel"):
        sub = commands.add_parser(command)
        sub.add_argument("id")
        if command == "approve":
            sub.add_argument("--sha256", required=True)
            sub.add_argument("--reviewer", required=True)
        if command == "work":
            sub.add_argument("--answers", type=Path, help="Saved agent answers, for a job approved with approve-agents")
        if command == "events":
            sub.add_argument("--after", type=int, default=0)
    grant = commands.add_parser("approve-agents", allow_abbrev=False,
                                help="Let named agents review an approved print map and choose label repairs")
    grant.add_argument("id", help="Approval of the draft")
    grant.add_argument("--critic-model", required=True)
    grant.add_argument("--repair-model", required=True)
    grant.add_argument("--reviewer", required=True)
    packet = commands.add_parser("prepare-review", help="Export an unsigned offline review for a planned job")
    packet.add_argument("id")
    packet.add_argument("--output", type=Path, required=True)
    packet.add_argument("--repeat-job")
    record = commands.add_parser("record-review", help="Confirm a human decision on the exact reviewed candidate",
                                 allow_abbrev=False)
    record.add_argument("id")
    record.add_argument("directory", type=Path)
    record.add_argument("file", type=Path)
    record.add_argument("--confirm-owner-review", action="store_true", required=True)
    status = commands.add_parser("review-status", help="Revalidate a candidate and its receipt")
    status.add_argument("id")
    status.add_argument("--rubric", action="store_true", help="Include separate synthetic agreement diagnostics")
    blank = commands.add_parser("rubric-template", help="Print an empty synthetic score sheet for a planned job")
    blank.add_argument("id")
    blank.add_argument("--reviewer-id", required=True)
    blank.add_argument("--round", type=int, required=True)
    score = commands.add_parser("rubric-record", allow_abbrev=False, help="Record one synthetic control score")
    score.add_argument("id")
    score.add_argument("file", type=Path)
    score.add_argument("--synthetic", action="store_true", required=True, help="Confirm a generated control")
    summary = commands.add_parser("rubric-report", help="Compare independent synthetic scores by pair and round")
    summary.add_argument("jobs", nargs="+")
    summary.add_argument("--seed", type=int, default=0)
    revise = commands.add_parser("revision-draft", help="Answer a revision request with a new proposal")
    revise.add_argument("id")
    revise.add_argument("file", type=Path)
    revise.add_argument("--receipt-sha256", required=True)
    revise.add_argument("--response", required=True)
    for command in ("proofs", "package-benchmark"):
        sub = commands.add_parser(command)
        sub.add_argument("printed", type=Path)
        sub.add_argument("web", type=Path)
        if command == "package-benchmark":
            sub.add_argument("--review", required=True, type=Path)
            sub.add_argument("--confirm-owner-review", required=True, action="store_true")
    public = commands.add_parser("salish-proof", help="Build the local San Juan print and offline web proofs")
    public.add_argument("--output", type=Path, required=True)
    decision = commands.add_parser("salish-decision", allow_abbrev=False,
                                   help="Record a human review of the local San Juan pair")
    decision.add_argument("directory", type=Path)
    decision.add_argument("--sha256", required=True)
    decision.add_argument("--reviewer", required=True)
    decision.add_argument("--decision", choices=["approve", "revise", "reject"], required=True)
    decision.add_argument("--notes", required=True)
    decision.add_argument("--confirm-owner-review", action="store_true", required=True)
    outside = commands.add_parser("map-review", allow_abbrev=False,
                                  help="Measure a print or web map made elsewhere and write a local report")
    outside.add_argument("map", help="PDF, image or http address. Nothing else is read")
    outside.add_argument("--permission", required=True, help="Why you may use this map, such as 'I made it'")
    outside.add_argument("--size", help="Intended print size, such as 11x17in, 420x594mm or a4")
    outside.add_argument("--reader", help="Who the map is for")
    outside.add_argument("--task", help="What the reader must do with it")
    outside.add_argument("--output", type=Path, help="New folder under runs/")
    cleanup = commands.add_parser("prune", allow_abbrev=False,
                                  help="Preview abandoned enqueue folders without touching registered jobs")
    cleanup.add_argument("--confirm", metavar="PIN", help="Remove only the exact previewed orphans")
    skills = commands.add_parser("skills", help="List local cartography skills or read one by name")
    skills.add_argument("name", nargs="?", help="Exact skill name from the list")
    from . import agent_cli
    agent_cli.register(commands)
    args = parser.parse_args()
    cmd = args.command
    try:
        if cmd == "skills":
            from .skills import catalog
            print(json.dumps(catalog(args.name), indent=2, ensure_ascii=False))
            return 0
        if cmd in ("agent-brief", "agent-design"):
            result = agent_cli.prepare(args)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(result.get("status") == "needs_input")
        if cmd == "map-review":
            from .outside.report import output_folder, review
            folder = output_folder(args.output)
            found = review(args.map, folder, permission=args.permission, size=args.size,
                           reader=args.reader, task=args.task)
            counts = {level: sum(f["severity"] == level for f in found["findings"])
                      for level in ("serious", "moderate", "minor")}
            print(json.dumps(dict(report=str(folder / "report.html"), findings=counts,
                                  unchecked=len(found["unchecked"])), indent=2))
            return 0
        if cmd == "salish-proof":
            from .salish import build
            print(json.dumps(build(args.output), indent=2))
            return 0
        if cmd == "salish-decision":
            from .salish import record
            record(args.directory, args.sha256, args.reviewer, args.decision, args.notes)
            print("Recorded a local decision only. No release authorized.")
            return 0
        if cmd in ("ai-plan", "ai-proof"):
            from .agents import plan
            from .agents.answers import Saved
            from .agents.models import Exchange, Ollama, Waiting
            from .agents.proof import proof
            if args.output.exists() or args.output.is_symlink():
                raise ValueError("Choose a new output directory")
            # Repeating an interrupted command finds its answers beside the output.
            answers = args.output.with_name(args.output.name + "-answers")
            model = Exchange(args.exchange) if args.exchange else Saved(Ollama(args.model), answers)
            try:
                if cmd == "ai-plan":
                    if args.brief == Path("-"):
                        raw = sys.stdin.buffer.read(8193)
                    elif args.brief.is_file():
                        with args.brief.open("rb") as stream:
                            raw = stream.read(8193)
                    else:
                        raise ValueError("Expected a text file or -")
                    result = plan(raw.decode("utf-8"), model, args.output)
                else:
                    if args.exchange and args.critic_model:
                        raise ValueError("Use separate conversations for exchange critics")
                    critic = Saved(Ollama(args.critic_model), answers) if args.critic_model else model
                    factory = Factory(Path(os.environ.get("CHART_CHANDLER_ROOT", WORKSPACE)) / "runs")
                    # Rebuild private candidates on every run. Only a completed
                    # proof consumes the requested output directory.
                    from tempfile import TemporaryDirectory
                    with TemporaryDirectory(dir=args.output.parent) as tmp:
                        staged = Path(tmp) / "proof"
                        result = proof(factory, args.approval_id, model, critic, staged)
                        if args.output.exists():
                            raise ValueError("Exchange and proof directories must be separate")
                        staged.rename(args.output)
            except Waiting as pending:
                print(json.dumps(dict(status="awaiting_reply", instructions=str(pending))))
                return 1
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] in ("proposed", "needs_human_review") else 1
        if cmd.startswith("pilot-"):
            from . import pilot
            if cmd == "pilot-preview":
                result = pilot.preview(args.directory, args.sha256, args.order)
            elif cmd == "pilot-diversity":
                result = pilot.diversity(args.directory, args.sha256)
            elif cmd == "pilot-verify":
                result = pilot.verify(args.directory, args.sha256)
            else:
                seed = pilot.DEFAULT_SEED if args.seed is None else args.seed
                result = (pilot.plan(seed) if cmd == "pilot-plan" else
                          pilot.rehearse(seed, progress=lambda text: print(text, file=sys.stderr, flush=True)))
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if cmd in ("propose", "proposal-drafts"):
            from .intake import propose
            from .intake.request import read_requirements
            from .intake.review import html
            if args.file == Path("-"):
                raw = sys.stdin.buffer.read(65537)
            elif args.file.is_file():
                with args.file.open("rb") as stream:
                    raw = stream.read(65537)
            else:
                raise ValueError("Expected a requirements file or -")
            document = read_requirements(raw)
            if cmd == "proposal-drafts":
                from .contracts import canonical, digest
                from .intake.bridge import drafts
                specs = drafts(document, version=args.mapspec_version)
                args.output.mkdir()
                written = []
                for spec in specs:
                    path = args.output / (spec["medium"] + ".mapspec.json")
                    with path.open("xb") as stream:
                        stream.write(canonical(spec) + b"\n")
                    written.append(dict(file=str(path), spec_sha256=digest(spec)))
                print(json.dumps(dict(proposal_sha256=digest(document), drafts=written), indent=2))
                return 0
            result = propose(document)
            if args.html:
                review = html(result)
                with args.html.open("x", encoding="utf-8") as stream:
                    stream.write(review)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0 if result["status"] == "proposed" else 1
        if cmd == "brief-draft":
            from .design.briefs import draft as brief_draft
            print(json.dumps(brief_draft(args.case, args.medium), indent=2))
            return 0
        if cmd == "atlas-draft":
            print(json.dumps(draft(args.source, args.medium, args.style), indent=2))
            return 0
        runs = Path(os.environ.get("CHART_CHANDLER_ROOT", WORKSPACE)) / "runs"
        if cmd == "prune":
            from .runner.maintenance import prune
            print(json.dumps(prune(runs, confirm=args.confirm), indent=2))
            return 0
        factory = Factory(runs)
        if cmd.startswith("agent-"):
            result = agent_cli.run(factory, args)
        elif cmd.startswith("rubric-"):
            from . import rubric_scores
            if cmd == "rubric-template":
                result = rubric_scores.template(factory, args.id, args.reviewer_id, args.round)
            elif cmd == "rubric-record":
                from .human_review import read_json
                result = rubric_scores.record(factory, args.id, read_json(args.file))
            else:
                result = rubric_scores.report(factory, args.jobs, seed=args.seed)
        elif cmd in ("prepare-review", "record-review", "review-status", "revision-draft"):
            from . import human_review
            if cmd == "prepare-review":
                result = human_review.prepare(factory, args.id, args.output, repeat=args.repeat_job)
            elif cmd == "record-review":
                result = human_review.record(factory, args.id, args.directory, args.file,
                                             confirm_owner_review=args.confirm_owner_review)
            elif cmd == "review-status":
                result = human_review.status(factory, args.id)
                if args.rubric:
                    from . import rubric_scores
                    result["synthetic_rubric"] = rubric_scores.report(factory, [args.id])
            else:
                result = human_review.revise(factory, args.id, human_review.read_json(args.file),
                                             receipt_sha256=args.receipt_sha256, response=args.response)
        elif cmd in ("proofs", "package-benchmark"):
            from .proofs import prepare
            result = prepare(factory.jobs.runs, args.printed, args.web, getattr(args, "review", None))
        elif cmd in ("interview", "draft"):
            if not args.file.is_file() or args.file.stat().st_size > 65536:
                raise ValueError("Expected a JSON file up to 64 KiB")
            from .intake.request import read_requirements
            payload = read_requirements(args.file.read_bytes())
            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object")
            if cmd == "interview":
                result = validate("map-plan", interview(payload))
            else:
                if isinstance(payload.get("id"), str) and payload["id"].startswith("planned-"):
                    result = factory.store.create(payload)
                else:
                    result = factory.store.create(dict(payload, status="draft"))
        elif cmd == "review":
            result = factory.store.get(args.id)
            if not result:
                raise ValueError("Unknown draft")
            if link := factory.store.revision(args.id):
                result["revision"] = link
        elif cmd == "approve":
            result = factory.authority.approve(args.id, args.sha256, args.reviewer)
        elif cmd == "approve-agents":
            result = factory.approve_agents(args.id, args.reviewer, critic=args.critic_model, repair=args.repair_model)
        elif cmd == "enqueue":
            result = factory.jobs.status(factory.enqueue(args.id))
        elif cmd == "work":
            team = None
            if args.answers:
                from .agents.answers import Replay
                from .agents.job import Team
                if not args.answers.is_dir():
                    raise ValueError("Expected a folder of saved answers")
                team = Team(Replay(args.answers), Replay(args.answers))
            result = factory.work(args.id, team)
        elif cmd == "events":
            result = factory.jobs.events(args.id, args.after)
        else:
            if cmd == "cancel":
                factory.jobs.cancel(args.id)
            result = factory.jobs.status(args.id)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return int(cmd == "work" and result["state"] != "PACKAGED")
    except (ValueError, KeyError, OSError, TypeError, RuntimeError, sqlite3.Error) as error:
        print(f"{cmd} refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
