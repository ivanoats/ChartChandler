"""Exception summaries for the ledger and separate private job diagnostics."""
from collections import deque
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from uuid import uuid4

from .maintenance import directory_fd
from .policies import AGENT_STAGES, Blocked

_PREFIX = "failure-v1:"
_PACKAGE = Path(__file__).parent.parent

# Never interpolate exception text. Adapter messages can contain whole inputs,
# process arguments, opaque secrets or a path with no recognizable prefix.
_REASONS = {
    "input or approval mismatch", "approval no longer valid", "runtime exhausted", "retry budget exhausted",
    "manifest mismatch", "artifact mismatch", "ambiguous stage recovery", "invalid stage intent",
    "symlink", "unsupported file", "empty stage", "invalid repair", "unclaimed stage output",
    "unbound prior attempt", "invalid prior evidence", "changed placement decision", "invalid pending evidence",
    "missing or unexpected evidence adapter", "missing placement policy", "invalid archived repair count",
    "incomplete repair archive", "invalid evidence checkpoint order", "Saved answer has changed",
    "Expected a regular saved answer", "Another model already answered this. Use a new directory.",
}
_HINTS = {
    Blocked: "The worker refused this operation. Check the job inputs and approval.",
    json.JSONDecodeError: "Check the format of the JSON input.",
    FileNotFoundError: "A required file or executable is missing.",
    PermissionError: "Check access to the job inputs and output directory.",
    TimeoutError: "An operation timed out.",
    OSError: "Check local files and free disk space.",
    subprocess.CalledProcessError: "A required local process failed.",
    sqlite3.OperationalError: "A database operation failed.",
    KeyError: "Check for a missing input or stage.",
    ValueError: "Check the stage inputs and configuration.",
    TypeError: "Check the adapter's input and output types.",
    RuntimeError: "The adapter failed during execution.",
    Exception: "Unexpected worker error.",
}


def _summary(error):
    # MissingAnswer lives in an optional agent adapter. Avoid importing it
    # into the standalone worker, which must run without site packages.
    if type(error).__name__ == "MissingAnswer":
        return "MissingAnswer", "Supply the saved answer for this request."
    kind = next((cls for cls in _HINTS if isinstance(error, cls)), Exception)
    args = BaseException.args.__get__(error)
    message = args[0] if len(args) == 1 and type(args[0]) is str and args[0] in _REASONS else _HINTS[kind]
    return kind.__name__, message


def _frames(error):
    # Retain call order and line numbers without reading any source, locals
    # or exception chains. External adapters do not supply trusted identifiers.
    frames = deque(maxlen=32)
    tb = error.__traceback__
    while tb:
        code = tb.tb_frame.f_code
        path = Path(code.co_filename)
        if path.is_relative_to(_PACKAGE) and ".." not in path.parts:
            frames.append(dict(module=path.relative_to(_PACKAGE).as_posix(), function=code.co_name, line=tb.tb_lineno))
        else:
            frames.append(dict(module="external", line=tb.tb_lineno))
        tb = tb.tb_next
    return list(frames)


def _save(runs, job, payload):
    if not re.fullmatch(r"[0-9a-f]{32}", job):
        return None
    name = f"failure-{uuid4().hex}.json"
    with directory_fd(runs) as root, directory_fd(job, root) as folder:
        # A process exit before the terminal commit can leave unbound files.
        if sum(item.startswith("failure-") for item in os.listdir(folder)) >= 8:
            return None
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(folder)
    return name


def record(runs, job, stage, error):
    """Only the committed terminal event binds a private file to a failure."""
    kind, message = _summary(error)
    summary = dict(stage=stage, type=kind, message=message)
    try:
        name = _save(runs, job, dict(summary, traceback=_frames(error)))
    except OSError:
        # A write failure must not hide the original failure or force a retry.
        name = None
    return _PREFIX + json.dumps(dict(summary, diagnostic=name))


def _safe_failure(data):
    if not isinstance(data, dict) or data.keys() != {"stage", "type", "message", "diagnostic"}:
        return False
    name = data["diagnostic"]
    return (data["stage"] in {*AGENT_STAGES, "validation", "verification", "repair"}
            and data["type"] in {cls.__name__ for cls in _HINTS} | {"MissingAnswer"}
            and data["message"] in (_REASONS | set(_HINTS.values()) | {"Supply the saved answer for this request."})
            and (name is None or re.fullmatch(r"failure-[0-9a-f]{32}\.json", name)))


def event(row):
    """Preserve the legacy detail string for event consumers."""
    result = dict(row)
    detail = result.get("detail")
    if isinstance(detail, str) and detail.startswith(_PREFIX):
        try:
            failure = json.loads(detail.removeprefix(_PREFIX))
            if not _safe_failure(failure):
                raise ValueError("Invalid diagnostic")
        except (ValueError, TypeError, RecursionError):
            result["detail"] = "Unreadable worker diagnostic"
        else:
            result.update(detail=failure["type"], failure=failure)
    return result
