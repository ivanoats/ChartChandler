"""Save each model answer before anything acts on it. A restart reads it back."""
import json
import os
from pathlib import Path
from uuid import uuid4

from ..contracts import canonical, digest

VERSION = "saved-answer-1"
LIMIT = 1_000_000


class Saved:
    """Wrap a model. An identical request gets its first answer without a new call.

    The request carries the role, instructions, input, schema, image digest and
    scope, so a change to any of them is a new question. Use a new directory for
    an independent trial.
    """
    def __init__(self, model, directory: Path):
        self.model = model
        self.directory = directory
        # Two models must not share one answer, even for the same question.
        self.adapter = dict(type=type(model).__name__, name=getattr(model, "name", None))

    def answer(self, request, png, deadline):
        path = self.directory / f"{digest(request)}.json"
        if not os.path.lexists(path):
            identity, answer = self.model.answer(request, png, deadline)
            self._save(path, dict(version=VERSION, adapter=self.adapter, request=request, model=identity,
                                  answer=answer, answer_sha256=digest(answer)))
        record = self._read(path, request)
        # Let the adapter refuse different weights for the rest of a resumed run.
        if resume := getattr(self.model, "resume", None):
            resume(record["model"])
        return record["model"], record["answer"]

    def _save(self, path, record):
        """Publish a complete file in one step. If another run saved first, keep its answer."""
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = self.directory / f".saving-{uuid4().hex}"
        try:
            with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
                stream.write(canonical(record))
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temp, path)
            except FileExistsError:
                pass
        finally:
            temp.unlink(missing_ok=True)
        folder = os.open(self.directory, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)

    def _read(self, path, request):
        record = read_answer(path, request)
        if record["adapter"] != self.adapter:
            raise ValueError("Another model already answered this. Use a new directory.")
        return record


def read_answer(path, request):
    """A damaged answer stops the run. It is never a reason to ask again."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("Expected a regular saved answer")
    raw = path.read_bytes()
    try:
        record = json.loads(raw)
        intact = (canonical(record) == raw and record["version"] == VERSION
                  and record["request"] == request and record["answer_sha256"] == digest(record["answer"]))
    except (ValueError, KeyError, TypeError, RecursionError):
        intact = False
    if not intact:
        raise ValueError("Saved answer has changed")
    return record


class MissingAnswer(ValueError):
    """A replay has no saved answer to this exact question."""


class Replay:
    """Give back answers that a detached proof saved. Never calls a model, so it costs nothing."""
    name = "replay"
    cost_usd = 0

    def __init__(self, directory: Path):
        self.directory = directory

    def answer(self, request, png, deadline):
        path = self.directory / f"{digest(request)}.json"
        if not os.path.lexists(path):
            raise MissingAnswer(f"No saved {request['role']} answer for request {digest(request)}")
        record = read_answer(path, request)
        return record["model"], record["answer"]
