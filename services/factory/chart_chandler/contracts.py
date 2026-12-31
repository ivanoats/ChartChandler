"""Contracts shared by CLI, registry and the local worker."""
import json
import re
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError, validators

from .hashing import canonical as canonical, digest as digest, digest_bytes as digest_bytes

_RESOURCES = Path(__file__).resolve().with_name("resources")
INSTALLED = _RESOURCES.is_dir()
ROOT = _RESOURCES if INSTALLED else Path(__file__).resolve().parents[3]
# Installed package data may be read-only. Keep local ledgers in the caller's workspace.
WORKSPACE = Path.cwd() if INSTALLED else ROOT
BASE_CHECKS = {"GEO-01", "GEO-02", "GEO-04", "SRC-01", "RUN-01", "VIS-01", "DEL-01"}
EXTRA_CHECKS = {"print": {"PRT-01", "PRT-02", "PRT-03"}, "web": {"WEB-01"}}


def require_web_workspace():
    if INSTALLED:
        raise ValueError("Web rendering and browser checks require the source checkout. "
                         "Follow the README quickstart to install pnpm dependencies and Chromium.")


def save(path: Path, value):
    path.write_bytes(canonical(value) + b"\n")


def _pattern(validator, pattern, value, schema):
    # JSON Schema uses ECMAScript anchors. Python's $ also matches before a
    # final newline. All anchored patterns in the local contracts mean full ID.
    if pattern.startswith("^") and pattern.endswith("$"):
        if isinstance(value, str) and not re.fullmatch(pattern, value):
            yield ValidationError(f"{value!r} does not match {pattern!r}")
    else:
        yield from Draft202012Validator.VALIDATORS["pattern"](validator, pattern, value, schema)


ContractValidator = validators.extend(Draft202012Validator, {"pattern": _pattern})


@lru_cache
def validator(name, *, source_slugs=None):
    if name == "v0.2/mapspec":
        from copy import deepcopy
        schema = deepcopy(validator("mapspec").schema)
        schema["title"] = "Chart Chandler reviewed MapSpec v0.2"
        schema["properties"].update(json.loads((ROOT / "spec/v0.2/mapspec.overlay.json").read_bytes()))
        schema["required"].append("reviewed_proposal")
    elif name.startswith("v0.3-atlas/"):
        # Resolve a closed registry of local overlays, never a path from a job.
        profile = json.loads((ROOT / "spec/v0.3-atlas/profile.json").read_bytes())
        kind = name.split("/", 1)[1]
        if kind not in profile["changes"]:
            raise ValueError("Unknown atlas contract")
        from copy import deepcopy
        schema = deepcopy(validator(profile["base"] + "/" + kind).schema)
        schema["title"] += "Atlas2"
        schema["properties"]["contract_profile"] = {"const": profile["id"]}
        schema["required"].append("contract_profile")
        for path, value in profile["changes"][kind].items():
            *parts, key = path.split(".")
            field = schema["properties"]
            for part in parts:
                field = field[part]
            field[key] = value
    else:
        schema = json.loads((ROOT / "spec" / f"{name}.schema.json").read_bytes())
    if name == "intake/requirements":
        # The frozen schema describes the original cohort. Bind the live allowlist here.
        if source_slugs is None:
            from .data.catalog import SOURCES
            source_slugs = tuple(SOURCES)
        schema["properties"]["geography"]["oneOf"][0]["properties"]["source"]["enum"] = list(source_slugs)
    Draft202012Validator.check_schema(schema)
    return ContractValidator(schema, format_checker=FormatChecker())


def validate(name, value, *, source_slugs=None):
    canonical(value)
    if name == "mapspec" and isinstance(value, dict) and value.get("version") == "0.2":
        name = "v0.2/mapspec"
    error = next(validator(name, source_slugs=source_slugs).iter_errors(value), None)
    if error:
        raise ValueError(f"{name} {error.json_path}: {error.message}")
    return value


def semantics(spec):
    canonical(spec)
    extent = spec["geography"]["extent"]
    if extent and not (extent[0] < extent[2] and extent[1] < extent[3]):
        raise ValueError("Invalid extent order")
    for field in ("sources", "layers"):
        ids = [item["id"] for item in spec[field]]
        if len(set(ids)) != len(ids):
            raise ValueError(f"Duplicate ID in {field}")
    sources = {source["id"] for source in spec["sources"]}
    if any(layer["source_id"] not in sources for layer in spec["layers"]):
        raise ValueError("Missing source reference")
    medium = spec["medium"]
    for key in EXTRA_CHECKS:
        if (medium == key) != (spec[key] is not None):
            raise ValueError(f"Incorrect {key} settings")
    if spec["web"] and not spec["web"]["keyboard_access"]:
        raise ValueError("Keyboard access is required")
    if not (BASE_CHECKS | EXTRA_CHECKS.get(medium, set())).issubset(spec["acceptance_checks"]):
        raise ValueError("Missing mandatory checks")
