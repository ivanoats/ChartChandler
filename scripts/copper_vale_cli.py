"""Opt-in synthetic Copper Vale experiment using subscription-authenticated CLIs."""
import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from chart_chandler.agents import plan
from chart_chandler.agents.models import remaining
from chart_chandler.agents.proof import proof
from chart_chandler.contracts import ROOT, digest
from chart_chandler.intake.request import read_requirements
from chart_chandler.workflow import Factory

BRIEF = ("Make a two-page paper trail map of fictional Copper Vale for walk leaders. "
         "Show where each bend lies relative to the nearest stream. Use large type and prioritize detail.\n")
CODEX = ["codex", "exec", "--ignore-user-config", "--skip-git-repo-check",
         "--ephemeral", "--sandbox", "read-only", "--no-subagents", "--color", "never",
         "-c", 'web_search="disabled"', "-c", "project_doc_max_bytes=0"]
for feature in ("apps", "computer_use", "memories", "plugins", "shell_tool", "unified_exec"):
    CODEX.extend(["--disable", feature])
CLAUDE = ["claude", "--safe-mode", "-p", "--strict-mcp-config", "--tools", "",
          "--permission-mode", "dontAsk", "--no-session-persistence", "--no-chrome",
          "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]


def invoke(args, data="", timeout=20):
    # Keep the existing account sessions. Do not inherit API keys, endpoint
    # overrides, agent session IDs, workspace settings or shell hooks.
    env = {k: os.environ[k] for k in ("HOME", "PATH", "USER", "LANG", "TMPDIR") if k in os.environ}
    with TemporaryDirectory() as cwd:
        result = subprocess.run(args, input=data, capture_output=True, text=True, cwd=cwd,
                                timeout=timeout, env=env)
    if result.returncode:
        raise RuntimeError(f"{args[0]} exited {result.returncode}. Check subscription status and CLI version.")
    return result


def subscriptions():
    codex = invoke(["codex", "login", "status"])
    if "Logged in using ChatGPT" not in codex.stdout + codex.stderr:
        raise ValueError("A ChatGPT login is required")
    auth = json.loads(invoke(["claude", "--safe-mode", "auth", "status"]).stdout)
    if (not auth.get("loggedIn") or auth.get("authMethod") != "claude.ai"
            or auth.get("apiProvider") != "firstParty" or not auth.get("subscriptionType")):
        raise ValueError("A Claude subscription login is required")


def prompt(request):
    return (request["instructions"] + "\nUse only the supplied evidence. No tools. "
            "Return only a JSON object, without Markdown, matching this schema:\n"
            + json.dumps(request["schema"]) + "\nInput data:\n" + json.dumps(request["input"]))


class Cartographer:
    def answer(self, request, png, deadline):
        if png or request["role"] not in {"cartographer", "repair"}:
            raise ValueError("Unexpected cartography request")
        print("Codex", request["role"], flush=True)
        start = monotonic()
        result = invoke([*CODEX, "-"], prompt(request), min(150, remaining(deadline)))
        model = next((s.split(":", 1)[1].strip() for s in result.stderr.splitlines()
                      if s.startswith("model: ")), "CLI default")
        return (dict(provider="codex", name=model, seconds=round(monotonic()-start, 2)),
                read_requirements(result.stdout.strip().encode()))


class Critic:
    def answer(self, request, png, deadline):
        if request["role"] != "critic" or not png:
            raise ValueError("Expected an independent sheet inspection")
        print("Claude Code inspecting sheet", request["input"]["sheet"], flush=True)
        parts = [dict(type="image", source=dict(type="base64", media_type="image/png",
                                               data=base64.b64encode(png).decode("ascii"))),
                 dict(type="text", text=prompt(request))]
        packet = dict(type="user", message=dict(role="user", content=parts))
        start = monotonic()
        result = invoke(CLAUDE, json.dumps(packet)+"\n", min(150, remaining(deadline)))
        events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        end = events[-1] if events else {}
        if end.get("type") != "result" or end.get("is_error") or end.get("subtype") != "success":
            raise ValueError("Claude Code did not complete the sheet inspection")
        identity = dict(provider="claude-code", models=sorted(end.get("modelUsage", {})),
                        seconds=round(monotonic()-start, 2))
        return identity, read_requirements(end["result"].strip().encode())


def trial(output, *, stream_review=False, crossing_insets=False, paired_insets=False):
    output.mkdir(mode=0o700)
    (output / "brief.txt").write_text(BRIEF)
    producer = Cartographer()
    proposal = plan(BRIEF, producer, output / "plan", stream_review=stream_review,
                    crossing_insets=crossing_insets, paired_insets=paired_insets)
    print(json.dumps(proposal), flush=True)
    if proposal["status"] != "proposed" or [d["file"] for d in proposal["drafts"]] != ["print.mapspec.json"]:
        raise ValueError("Expected a single print proposal")
    spec = json.loads((output / "plan/print.mapspec.json").read_bytes())
    if (digest(spec) != proposal["drafts"][0]["spec_sha256"]
            or not spec["synthetic"] or spec["sources"][0]["uri"] != "fixtures/copper-vale.geojson"
            or "large_type" not in proposal["requirements"]["needs"] or proposal["design"]["scale"] != 20000
            or proposal["requirements"]["page_budget"] != 2 or proposal["design"]["page_count"] != 2):
        raise ValueError("Outside the two-sheet fictional Copper Vale experiment")
    # This registry is created afresh and discarded. No owner identity or
    # ordinary job registry can be supplied to this benchmark.
    with TemporaryDirectory() as directory:
        factory = Factory(Path(directory).resolve())
        draft = factory.store.create(spec)
        receipt = factory.authority.approve(draft["id"], digest(spec), "TEST DOUBLE · Copper Vale only")
        return proof(factory, receipt["id"], producer, Critic(), output / "proof")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--use-subscriptions", action="store_true",
                        help="Send the fixed synthetic task to Codex and pages to Claude Code")
    parser.add_argument("--stream-review", action="store_true",
                        help="Start from leader lines and let Codex respond to confirmed stream occlusion")
    parser.add_argument("--crossing-insets", action="store_true",
                        help="Start from pale-edged streams and let Codex design enlarged crossing details")
    parser.add_argument("--paired-insets", action="store_true",
                        help="Keep both previous crossing details and design a second inset on sheet 2")
    args = parser.parse_args()
    if not args.use_subscriptions:
        print(BRIEF + "Preview only. No model calls.")
        return
    subscriptions()
    root = ROOT / "runs"
    root.mkdir(exist_ok=True)
    output = root / ("copper-cli-" + uuid4().hex[:12])
    print(output, flush=True)
    result = trial(output, stream_review=args.stream_review,
                   crossing_insets=args.crossing_insets, paired_insets=args.paired_insets)
    print(result["status"], [a.get("insets", a["placement"]) for a in result["attempts"]])
    return int(result["status"] != "needs_human_review")


if __name__ == "__main__":
    raise SystemExit(main())
