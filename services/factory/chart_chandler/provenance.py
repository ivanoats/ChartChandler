"""Offline E4 companions to frozen run evidence. No execution or QA authority."""
from copy import deepcopy
from hashlib import sha256
from typing import Any

from .contracts import canonical, digest, validate, validator

FROZEN = "v0.3/run-manifest"
COMPANION = "v0.4/run-manifest"
Document = dict[str, Any]


def _check(schema: str, record: Document) -> None:
    # A malformed record may contain raw prompts or answers. JSON Schema's
    # default diagnostic includes the rejected value, even for unknown keys.
    try:
        validate(schema, record)
        return
    except (TypeError, ValueError):
        pass
    # Raise outside the handler so __context__ cannot expose the rejected payload.
    raise ValueError(f"Invalid {schema} record")


def _sha(raw: bytes) -> str:
    if not isinstance(raw, bytes) or not raw:
        raise ValueError("Expected nonempty bytes")
    return sha256(raw).hexdigest()


def advisory_model(model_id: str, *, revision: bytes, prompt: bytes, inputs: bytes, output: bytes) -> Document:
    """Hash the exact revision artifact, prompt/configuration, input and answer separately."""
    model = dict(id=model_id, revision_sha256=_sha(revision), prompt_sha256=_sha(prompt),
                 input_sha256=_sha(inputs), output_sha256=_sha(output), advisory_only=True)
    schema = validator(COMPANION)
    if not schema.evolve(schema=schema.schema["properties"]["model"]).is_valid(model):
        raise ValueError("Invalid advisory model identity")
    return model


def validate_run(record: Document, *, base: Document | None = None) -> Document:
    """Check record shape and binding only. Callers must independently verify the frozen bundle."""
    if not isinstance(record, dict):
        raise ValueError("Expected a run manifest")
    if record.get("version") == "0.3" and base is None:
        _check(FROZEN, record)
        return record
    if record.get("version") != "0.4" or base is None:
        raise ValueError("Expected a frozen run or a 0.4 companion with its frozen base")
    _check(FROZEN, base)
    _check(COMPANION, record)
    if record["base_run_sha256"] != digest(base):
        raise ValueError("Wrong frozen run digest")
    expected = dict(base, version="0.4", base_run_sha256=record["base_run_sha256"], model=record["model"])
    if canonical(record) != canonical(expected):
        raise ValueError("Companion changed the frozen run")
    return record


def record_run(base: Document, *, model: Document | None = None) -> Document:
    """Make a detached companion without modifying the original evidence."""
    _check(FROZEN, base)
    record = dict(base, version="0.4", base_run_sha256=digest(base), model=model)
    return validate_run(deepcopy(record), base=base)


def verify_advice(record: Document, *, base: Document, model_id: str, revision: bytes,
                  prompt: bytes, inputs: bytes, output: bytes) -> None:
    """Require a populated companion matching the caller's independently supplied material."""
    validate_run(record, base=base)
    expected = advisory_model(model_id, revision=revision, prompt=prompt, inputs=inputs, output=output)
    if record.get("model") != expected:
        raise ValueError("Advisory provenance mismatch")
