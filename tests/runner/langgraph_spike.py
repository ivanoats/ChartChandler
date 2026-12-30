# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#   "langgraph>=1,<2",
#   "langgraph-checkpoint-sqlite>=3,<5",
# ]
# ///
"""S3 controlled local replay. No model, real approval, publication or runtime import."""
import os
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from typing import TypedDict


def deny_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise PermissionError("offline experiment")


for name in tuple(os.environ):
    if name.startswith(("LANGCHAIN_", "LANGSMITH_")):
        del os.environ[name]
os.environ["LANGSMITH_TRACING"] = "false"
sys.addaudithook(deny_network)

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, RetryPolicy, interrupt

CONFIG = {"configurable": {"thread_id": "fictional-job"}}
CANDIDATE = b"local mock output"


class State(TypedDict):
    status: str
    cost: int


class TemporaryFault(Exception):
    pass


def pipeline(folder, saver, mode, crash=False):
    def log(message):
        with (folder / "events").open("a") as file:
            print(message, file=file)

    def approval(state):
        if state["cost"] != 0:
            return {"status": "BLOCKED"}
        decision = interrupt("mock decision")
        return {"status": "APPROVED" if decision is True else "CANCELLED"}

    def source(state):
        log("source")
        return {"status": "SOURCED"}

    def design(state):
        log("design")
        return {"status": "DESIGNED"}

    def render(state):
        log("render")
        if mode == "overlap":
            # The first invocation still owns a live callback when another
            # dispatcher resumes the same durable thread on a new connection.
            with SqliteSaver.from_conn_string(str(folder / "checkpoints.sqlite")) as other:
                peer = pipeline(folder, other, "plain")
                assert peer.get_state(CONFIG).next == ("render",)
                peer.invoke(None, CONFIG, durability="sync")
        if mode == "retry" and not (folder / "fault").exists():
            (folder / "fault").touch()
            raise TemporaryFault()
        if mode == "exhaust":
            raise TemporaryFault()
        target = folder / "candidate"
        if mode not in {"plain", "overlap"} and target.exists():
            if target.read_bytes() != CANDIDATE:
                return {"status": "BLOCKED"}
            log("reconciled")
        else:
            log("write")
            pending = folder / "pending"
            pending.write_bytes(CANDIDATE)
            pending.replace(target)
            if crash:
                os._exit(42)
        return {"status": "RENDERED"}

    def evaluate(state):
        log("evaluate")
        if (folder / "candidate").read_bytes() != CANDIDATE:
            return {"status": "BLOCKED"}
        return {"status": "MOCK_CHECKED"}

    graph = StateGraph(State)
    graph.add_node("approval", approval)
    graph.add_node("source", source)
    graph.add_node("design", design)
    graph.add_node("render", render, retry_policy=RetryPolicy(
        initial_interval=0.01, max_attempts=3, jitter=False, retry_on=TemporaryFault))
    graph.add_node("evaluate", evaluate)
    graph.add_edge(START, "approval")
    graph.add_conditional_edges("approval", lambda s: "source" if s["status"] == "APPROVED" else END)
    graph.add_edge("source", "design")
    graph.add_edge("design", "render")
    graph.add_conditional_edges("render", lambda s: "evaluate" if s["status"] == "RENDERED" else END)
    graph.add_edge("evaluate", END)
    return graph.compile(checkpointer=saver)


def exercise(folder, mode):
    db_path = str(folder / "checkpoints.sqlite")
    log = folder / "events"
    log.touch()
    with SqliteSaver.from_conn_string(db_path) as saver:
        graph = pipeline(folder, saver, mode)
        answer = graph.invoke({"status": "DRAFT", "cost": int(mode == "budget")}, CONFIG, durability="sync")
        if mode == "budget":
            assert answer["status"] == "BLOCKED" and not log.read_bytes()
            print("budget: blocked before production")
            return
        assert answer["__interrupt__"] and not log.read_bytes()

    crash = mode in {"plain", "guarded", "tamper"}
    if crash:
        child = subprocess.run([sys.executable, __file__, str(folder), mode], timeout=30)
        assert child.returncode == 42
        assert log.read_text().splitlines() == ["source", "design", "render", "write"]
        if mode == "tamper":
            (folder / "candidate").write_bytes(b"altered")

    with SqliteSaver.from_conn_string(db_path) as saver:
        graph = pipeline(folder, saver, mode)
        if crash:
            assert graph.get_state(CONFIG).next == ("render",)
        try:
            answer = graph.invoke(None if crash else Command(resume=mode != "cancel"),
                                  CONFIG, durability="sync")
        except TemporaryFault:
            assert mode == "exhaust" and log.read_text().splitlines() == ["source", "design"] + ["render"] * 3
            print("exhaust: stopped after 3 attempts within one invocation")
            return
        events = log.read_text().splitlines()
        if mode == "cancel":
            assert answer["status"] == "CANCELLED" and not events
        elif mode == "overlap":
            assert events.count("source") == events.count("design") == 1
            assert events.count("render") == events.count("write") == events.count("evaluate") == 2
        elif mode == "tamper":
            assert answer["status"] == "BLOCKED" and events.count("write") == 1 and "evaluate" not in events
        else:
            assert answer["status"] == "MOCK_CHECKED"
            assert events.count("source") == events.count("design") == events.count("evaluate") == 1
            assert events.count("render") == 2
            assert events.count("write") == (2 if mode == "plain" else 1)
            assert events.count("reconciled") == int(mode == "guarded")
        print(f"{mode}: {answer['status']}, {', '.join(events) or 'no work'}")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled for this spike")
    if len(sys.argv) == 3:
        folder = Path(sys.argv[1])
        with SqliteSaver.from_conn_string(str(folder / "checkpoints.sqlite")) as saver:
            pipeline(folder, saver, sys.argv[2], crash=True).invoke(Command(resume=True), CONFIG, durability="sync")
        raise AssertionError("missing injected crash")
    print("Python", sys.version.split()[0], "LangGraph", version("langgraph"),
          "SQLite saver", version("langgraph-checkpoint-sqlite"))
    for case in ("plain", "guarded", "tamper", "cancel", "budget", "retry", "exhaust", "overlap"):
        with tempfile.TemporaryDirectory() as work:
            exercise(Path(work), case)
