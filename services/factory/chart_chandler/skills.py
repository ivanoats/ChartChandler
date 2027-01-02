"""Read the six reviewed cartography guides without starting a worker or a model."""
import json
import re

from .hashing import digest_bytes
from .workspace import ROOT

# The shipped skills use one-line plain scalars and a quoted semantic version.
# Fail on format drift rather than interpreting arbitrary YAML or searching user directories.
_HEADER = re.compile(
    r'---\nname: (cartographic-[a-z]+)\ndescription: ([^\n]+)\n'
    r'metadata:\n  version: "(\d+\.\d+\.\d+)"\n---\n'
)


def _resource(relative):
    path = ROOT / ".agents" / "skills" / relative
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Expected a local skill file without symbolic links")
    return path.read_bytes()


def _read(name, include_body):
    raw = _resource(f"{name}/SKILL.md")
    markdown = raw.decode("utf-8")
    text = markdown.replace("\r\n", "\n")
    header = _HEADER.match(text)
    if not header or header[1] != name or not text[header.end():].strip():
        raise ValueError(f"Invalid skill file for {name}")
    entry = dict(name=name, description=header[2], version=header[3], sha256=digest_bytes(raw))
    if include_body:
        entry["markdown"] = markdown
    return entry


def catalog(name=None):
    """Only named entries ship. Keep practice cases and unrelated skills out of active advice."""
    names = json.loads(_resource("catalog.json"))
    if not isinstance(names, list) or not names or not all(
        isinstance(key, str) and re.fullmatch(r"cartographic-[a-z]+", key) for key in names
    ):
        raise ValueError("Invalid skill name or catalog")
    if len(set(names)) != len(names):
        raise ValueError("Repeated skill name")
    if name is None:
        return [_read(key, False) for key in names]
    if name not in names:
        raise ValueError("Unknown cartography skill. Run chart-chandler skills to list exact names.")
    return _read(name, True)
