"""Local transport for the opt-in synthetic print trial. No model discovery or downloads."""
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import re

from PIL import Image

from ..contracts import canonical, digest, digest_bytes, ContractValidator
from .models import Ollama


def revision(name, root=None):
    """Ollama can return a nested registry manifest instead of its on-disk envelope."""
    if not isinstance(name, str) or not re.fullmatch("[a-z0-9][a-z0-9._-]*:[a-z0-9][a-z0-9._-]*", name):
        raise ValueError("Expected an installed local library name and tag")
    root = root or Path.home() / ".ollama/models"
    raw = (root / "manifests/registry.ollama.ai/library").joinpath(*name.split(":")).read_bytes()
    outer = json.loads(raw)
    layer = outer["layers"][-1]
    pin = digest_bytes(raw)
    if layer["mediaType"] != "application/vnd.docker.distribution.manifest.v2+json":
        return pin, pin
    ref = layer["digest"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", ref):
        raise ValueError("Malformed nested manifest reference")
    data = (root / "blobs" / ref.replace(":", "-")).read_bytes()
    inner = json.loads(data)
    if (digest_bytes(data) != ref[7:] or len(data) != layer["size"] or inner["config"] != outer["config"]
            or inner["layers"] != outer["layers"][:-1]):
        raise ValueError("Installed model and runtime manifest differ")
    return pin, ref[7:]


def _preview(png):
    if png is None:
        return None
    with Image.open(BytesIO(png), formats=("PNG",)) as image:
        image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, "PNG")
        return output.getvalue()


def _wire(request, names):
    """Encode conditional fields as a single finite choice for the local grammar."""
    data = deepcopy(request["input"])
    prompt = request["instructions"] + " Be concise. Give one short sentence per explanation."
    props = deepcopy(request["schema"]["properties"])
    for value in props.values():
        value.pop("pattern", None)
    if request["role"] == "critic":
        data["stop_names"] = {key: names[key] for key in data["stops"]}
        features = props.pop("feature")["enum"]
        props.pop("severity")
        props.pop("verdict")
        choices = ["clear", "abstain", *(f"{level}:{key}" for key in features if key
                                          for level in ("minor", "serious"))]
        props = dict(finding=dict(enum=choices), **props)
        prompt += (" Encode verdict, severity and feature together as finding. Select clear, abstain, "
                   "or severity:feature for a concern. Use the printed names to match IDs. "
                   "Abstain if the association is uncertain. For legibility check whether a name "
                   "obscures detail the reader needs. Never invent a concern.")
    return dict(instructions=prompt, input=data,
                schema=dict(type="object", properties=props, required=list(props), additionalProperties=False))


def _decode(request, wire, answer):
    if not ContractValidator(wire["schema"]).is_valid(answer):
        raise ValueError("Invalid local structured answer")
    if request["role"] != "critic":
        return answer
    result = dict(answer)
    finding = result.pop("finding")
    if finding in {"clear", "abstain"}:
        return dict(result, verdict=finding, severity="none", feature=None)
    level, key = finding.split(":", 1)
    return dict(result, verdict="concern", severity=level, feature=key)


class LocalVision:
    provider = "ollama"
    cost_usd = 0

    def __init__(self, model, names, folder, limit, check):
        self.name, self.revision = model["name"], model["revision"]
        self.names, self.folder, self.limit, self.check = names, folder, limit, check
        self.runtime = Ollama(self.name)
        if model["provider"] != self.provider or type(limit) is not int or not 0 < limit <= 8:
            raise ValueError("Invalid local trial limits")
        self.folder.mkdir(mode=0o700, exist_ok=True)

    def answer(self, request, png, deadline):
        if request["role"] not in ("critic", "repair") or (request["role"] == "critic") != bool(png):
            raise ValueError("Unsupported trial role or image")
        if request["image_sha256"] != (digest_bytes(png) if png else None):
            raise ValueError("Sheet changed")
        pin, runtime = revision(self.name)
        if pin != self.revision:
            raise ValueError("Installed revision differs from approval")
        self.runtime.revision = runtime
        wire = _wire(request, self.names)
        preview = _preview(png)
        self.check()
        # Reserve before dispatch. An interrupted, unsaved reply must never be asked again.
        key = digest(request)
        if len(list(self.folder.glob("*.call"))) >= self.limit:
            raise ValueError("Per-map inference limit reached")
        receipt = dict(request_sha256=key, role=request["role"], wire=wire, runtime_sha256=runtime,
                       revision=pin, image_sha256=request["image_sha256"],
                       preview_sha256=digest_bytes(preview) if preview else None)
        with (self.folder / (key + ".call")).open("xb") as stream:
            stream.write(canonical(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        identity, answer = self.runtime.answer(wire, preview, deadline)
        if (identity["revision"] != runtime or identity["name"] != self.name
                or identity["provider"] != self.provider or revision(self.name) != (pin, runtime)):
            raise ValueError("Local model changed during inference")
        with (self.folder / (key + ".response")).open("xb") as stream:
            stream.write(canonical(dict(identity=identity, answer=answer)))
        return (dict(identity, revision=pin, runtime_sha256=runtime, transport_sha256=digest(receipt)),
                _decode(request, wire, answer))
