"""Local transport for the opt-in synthetic print trial. No model discovery or downloads."""
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image

from ..contracts import canonical, digest, digest_bytes, ContractValidator
from ..runner import _sync_dir, _write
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


def _publish(path, raw):
    """Durably publish a complete record without replacing a previous reservation or reply."""
    temp = path.with_name("." + uuid4().hex)
    try:
        _write(temp, raw)
        os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    _sync_dir(path.parent)


def _response(receipt, identity, answer):
    record = dict(transport_sha256=digest(receipt), identity=identity, answer=answer)
    return canonical(dict(record, response_sha256=digest(record)))


def _recover(call, response, receipt):
    """The receipt binds the response to the exact question, model and rendered preview."""
    issue = "missing or changed .call reservation"
    try:
        if call.is_symlink() or not call.is_file() or call.read_bytes() != canonical(receipt):
            raise ValueError(issue)
        issue = "missing or unsafe .response file"
        if response.is_symlink() or not response.is_file():
            raise ValueError(issue)
        issue = "corrupt or mismatched .response file"
        raw = response.read_bytes()
        reply = json.loads(raw)
        identity, answer = reply["identity"], reply["answer"]
        if (not isinstance(identity, dict) or raw != _response(receipt, identity, answer)
                or identity.get("name") != receipt["name"] or identity.get("provider") != receipt["provider"]
                or identity.get("revision") != receipt["runtime_sha256"]):
            raise ValueError(issue)
        return identity, answer
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError(f"Reserved call {call.stem} has a {issue}. Preserve the trial directory "
                         "and inspect the records. No inference was repeated.") from exc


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
        key = digest(request)
        receipt = dict(request_sha256=key, role=request["role"], wire=wire, runtime_sha256=runtime,
                       name=self.name, provider=self.provider, revision=pin, image_sha256=request["image_sha256"],
                       preview_sha256=digest_bytes(preview) if preview else None)
        call, response = self.folder / (key + ".call"), self.folder / (key + ".response")
        # Completion of a reserved call consumes no further slot, even at the cap.
        if not os.path.lexists(call) and not os.path.lexists(response):
            if len(list(self.folder.glob("*.call"))) >= self.limit:
                raise ValueError("Per-map inference limit reached")
            _publish(call, canonical(receipt))
            identity, answer = self.runtime.answer(wire, preview, deadline)
            if (identity["revision"] != runtime or identity["name"] != self.name
                    or identity["provider"] != self.provider or revision(self.name) != (pin, runtime)):
                raise ValueError("Local model changed during inference")
            _publish(response, _response(receipt, identity, answer))
        identity, answer = _recover(call, response, receipt)
        try:
            decoded = _decode(request, wire, answer)
            if not ContractValidator(request["schema"]).is_valid(decoded):
                raise ValueError("Invalid decoded local answer")
        except ValueError as exc:
            raise ValueError(f"Reserved call {key} has an invalid answer. Preserve the trial directory "
                             "and inspect the response. No inference will be repeated.") from exc
        return dict(identity, revision=pin, runtime_sha256=runtime, transport_sha256=digest(receipt)), decoded
