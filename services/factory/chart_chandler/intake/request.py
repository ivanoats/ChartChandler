"""The CLI and local API accept the same bounded JSON document."""
import json

from ..contracts import canonical


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Each requirement must appear only once")
    return obj


def read_requirements(raw: bytes):
    if len(raw) > 65536:
        raise ValueError("Expected JSON up to 64 KiB")
    try:
        answers = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        canonical(answers)
    except (RecursionError, OverflowError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Expected a valid UTF-8 requirements document") from error
    return answers
