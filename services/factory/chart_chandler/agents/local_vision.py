"""Local transport for the opt-in synthetic print trial. No model discovery or downloads."""
from bisect import bisect_left, bisect_right
from collections import Counter
from copy import deepcopy
from io import BytesIO
import json
from math import isclose
import os
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image

from ..contracts import canonical, digest, digest_bytes, ContractValidator
from ..runner import _sync_dir, _write
from .models import Ollama


STEPPED_VERSIONS = ("3", "4", "5")
BACKED_VERSIONS = ("2", *STEPPED_VERSIONS)


def _manifest_blob(root, layer):
    ref = layer["digest"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", ref):
        raise ValueError("Malformed nested manifest reference")
    data = (root / "blobs" / ref.replace(":", "-")).read_bytes()
    if digest_bytes(data) != ref[7:] or len(data) != layer["size"]:
        raise ValueError("Nested manifest bytes changed")
    return json.loads(data)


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
    inner = _manifest_blob(root, layer)
    payload = outer["layers"][:-1]
    # A multi-runner install may include the index before the selected manifest.
    # The other runners in that index are never authorized for this proposal.
    index_type = "application/vnd.ollama.manifest.list.v2+json"
    if payload and payload[-1]["mediaType"] == index_type:
        index = _manifest_blob(root, payload.pop())
        if (index.get("mediaType") != index_type or index.get("schemaVersion") != 2
                or not any(item.get("digest") == layer["digest"] and item.get("mediaType") == layer["mediaType"]
                           for item in index["manifests"])):
            raise ValueError("Selected runtime manifest is absent from the installed index")
    if inner["config"] != outer["config"] or inner["layers"] != payload:
        raise ValueError("Installed model and runtime manifest differ")
    return pin, layer["digest"][7:]


def _preview(png):
    if png is None:
        return None
    with Image.open(BytesIO(png), formats=("PNG",)) as image:
        image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, "PNG")
        return output.getvalue()


def _aligned_steps(top, lower, size, clearance):
    """Match the horizontal registration allowed by the recorded print version."""
    if top["width"] > lower["width"] + .05:
        return abs(top["x0"] - lower["x0"]) < .001
    if lower["width"] <= top["width"] + .05:
        return False
    if clearance == "5" and top["x0"] >= lower["x1"]:
        return False
    shift = top["x1"] - lower["x1"]
    if abs(shift) < .001:
        return True
    if clearance in ("4", "5") and abs(shift - .15*size) < .001:
        return True
    if clearance != "5":
        return False
    centered = abs((top["x0"] + top["x1"] - lower["x0"] - lower["x1"]) / 2) < .001
    return centered or abs(shift - min(6., .5*size)) < .001


def _stepped_names(rows, *, clearance):
    """Match two fitted, adjoining rows with the shorter line inset to the left or right."""
    rows.sort(key=lambda row: row[0]["top"])
    starts = [mask["top"] for mask, _ in rows]
    for top, first in rows:
        size = first["size"]
        # Only rows touching this seam can complete the name. Keep the
        # same registration tolerance as the independent PDF check.
        lo = bisect_left(starts, top["bottom"] - .001)
        hi = bisect_right(starts, top["bottom"] + .001)
        for lower, last in rows[lo:hi]:
            if (_aligned_steps(top, lower, size, clearance)
                    and first["fontname"] == last["fontname"] and isclose(size, last["size"])
                    and abs(top["bottom"] - lower["top"]) < .001
                    and abs(last["top"] - first["top"] - 1.15*size) <= .05):
                yield dict(text=first["text"] + " " + last["text"], top=first["top"], bottom=last["bottom"],
                           x0=min(first["x0"], last["x0"]), x1=max(first["x1"], last["x1"]))


def _backed_names(page, words, *, clearance):
    """Read complete stop names from their shared print background, never by adjacency alone."""
    rows = []
    for mask in page.rects:
        if not mask["fill"] or mask["stroke"]:
            continue
        lines = [word for word in words if mask["x0"] <= word["x0"] < word["x1"] <= mask["x1"]
                 and mask["top"] <= word["top"] < word["bottom"] <= mask["bottom"]]
        if len(lines) not in (1, 2):
            continue
        lines.sort(key=lambda word: word["top"])
        first, last = lines[0], lines[-1]
        size = first["size"]
        if (clearance in STEPPED_VERSIONS and len(lines) == 1
                and abs(mask["height"] - (8*size/11 + .575*size - 1)) <= .05
                and abs(first["x0"] - mask["x0"] - .05*size) <= .05
                and abs(mask["x1"] - first["x1"] - .05*size) <= .05):
            rows.append((mask, first))
            continue
        advance = (len(lines)-1) * 1.15 * size
        pad = .05 * size if len(lines) == 2 else 2
        if (abs(mask["height"] - (16*size/11 - 2 + advance)) > .05
                or abs(last["top"] - first["top"] - advance) > .05
                or abs(max(line["x1"]-line["x0"] for line in lines) + 2*pad - mask["width"]) > .05
                or any(line["fontname"] != first["fontname"] or not isclose(line["size"], size)
                       or abs(line["x0"]+line["x1"]-mask["x0"]-mask["x1"]) > .1 for line in lines)):
            continue
        yield dict(text=" ".join(line["text"] for line in lines), top=first["top"], bottom=last["bottom"],
                   x0=min(line["x0"] for line in lines), x1=max(line["x1"] for line in lines))
    yield from _stepped_names(rows, clearance=clearance)


def _positions(pdf, sheet, printed, *, clearance=None):
    """Read the actual type positions. No evaluator measurements or design scores."""
    import pdfplumber

    positions = {}
    with pdfplumber.open(BytesIO(pdf)) as document:
        if type(sheet) is not int or not 1 <= sheet <= len(document.pages):
            raise ValueError("Unknown critic sheet")
        page = document.pages[sheet - 1]
        words = page.extract_words(keep_blank_chars=True, use_text_flow=True, x_tolerance=.25,
                                   y_tolerance=.25, extra_attrs=["fontname", "size"])
        if clearance in BACKED_VERSIONS:
            words = _backed_names(page, words, clearance=clearance)
        for word in words:
            name = word["text"]
            if name not in printed:
                continue
            # A name appearing more than once cannot identify a unique place.
            if (name in positions or not 0 <= word["x0"] < word["x1"] <= page.width
                    or not 0 <= word["top"] < word["bottom"] <= page.height):
                positions[name] = None
                continue
            positions[name] = [round(50 * (word["x0"] + word["x1"]) / page.width, 1),
                               round(50 * (word["top"] + word["bottom"]) / page.height, 1)]
    return positions


def _grounded_wire(names, positions, data, features, prompt):
    stops = data.pop("stops")
    eligible = [key for key in stops if key in features]
    counts = Counter(names[key].casefold() for key in eligible)
    labels = {names[key]: positions[names[key]] for key in eligible
              if counts[names[key].casefold()] == 1 and positions.get(names[key])}
    data["label_centers_percent"] = labels
    choices = [f"stop:{name}" for name in labels]
    choices.extend(key for key in ("title", "legend", "route", "sheet") if key in features)
    prompt += (" Check each printed stop name at its label center [x%, y%] measured right and down "
               "from the top left of the whole image. Look for a label hiding a stream or crossing. "
               "Coordinates locate text only and imply no fault. Choose clear, abstain or a single finding. "
               "For a label use severity:stop:Printed Name and quote that exact name in location or observation. "
               "Name no other stop. Use severity:route only for the trail itself. Reserve title, legend and "
               "sheet for issues unrelated to a named stop. Abstain when uncertain or ambiguous.")
    return prompt, choices


def _grounded_target(request, wire, names, target, result):
    """Never redirect a critique to a different stop based on prose alone."""
    labels = wire["input"]["label_centers_percent"]
    if not names:
        return None if target.startswith("stop:") else target
    # Longest name first so 'East Bend' does not also match a stop called 'Bend'.
    pattern = "|".join(re.escape(n) for n in sorted(set(names.values()), key=len, reverse=True))
    cited = re.compile(r"(?<![\w'’\-])(?:" + pattern + r")(?![\w'’\-])", re.I)
    text = "\n".join(result[field] for field in ("location", "observation", "remedy", "uncertainty"))
    if any(int(n) != request["input"]["sheet"] for n in re.findall(r"\b(?:sheet|page)\s*(?:#\s*)?(\d+)\b", text, re.I)):
        return None
    mentions = {name.casefold() for name in cited.findall(text)}
    if not target.startswith("stop:"):
        return target if not mentions else None
    printed = target.removeprefix("stop:")
    if (printed not in labels or mentions != {printed.casefold()}
            or not any(cited.search(result.get(field, "")) for field in ("location", "observation"))):
        return None
    ids = [key for key in request["input"]["stops"] if names[key] == printed]
    return ids[0] if len(ids) == 1 else None


def _wire(request, names, *, positions=None):
    """Encode conditional fields as a single finite choice for the local grammar."""
    data = deepcopy(request["input"])
    prompt = request["instructions"] + " Be concise. Give one short sentence per explanation."
    props = deepcopy(request["schema"]["properties"])
    for value in props.values():
        value.pop("pattern", None)
    if request["role"] == "critic":
        features = props.pop("feature")["enum"]
        props.pop("severity")
        props.pop("verdict")
        if positions is not None:
            prompt, targets = _grounded_wire(names, positions, data, features, prompt)
        else:
            targets = [key for key in features if key]
            data["stop_names"] = {key: names[key] for key in data["stops"]}
            prompt += (" Encode verdict, severity and feature together as finding. Select clear, abstain, "
                       "or severity:feature for a concern. Use the printed names to match IDs. "
                       "Abstain if the association is uncertain. For legibility check whether a name "
                       "obscures detail the reader needs. Never invent a concern.")
        choices = ["clear", "abstain", *(f"{level}:{key}" for key in targets for level in ("minor", "serious"))]
        props = dict(finding=dict(enum=choices), **props)
    return dict(instructions=prompt, input=data,
                schema=dict(type="object", properties=props, required=list(props), additionalProperties=False))


def _decode(request, wire, answer, *, names=None):
    if not ContractValidator(wire["schema"]).is_valid(answer):
        raise ValueError("Invalid local structured answer")
    if request["role"] != "critic":
        return answer
    result = dict(answer)
    finding = result.pop("finding")
    if finding in {"clear", "abstain"}:
        return dict(result, verdict=finding, severity="none", feature=None)
    level, key = finding.split(":", 1)
    if names is not None:
        key = _grounded_target(request, wire, names, key, result)
        if key is None:
            return dict(result, verdict="abstain", feature=None, severity="none",
                        uncertainty="Grounding check abstained. The named evidence did not uniquely support this target.")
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

    def __init__(self, model, names, folder, limit, check, *, grounded=False):
        self.grounding = "printed-names-1" if grounded else None
        self.sheet = None
        self.name, self.revision = model["name"], model["revision"]
        self.names, self.folder, self.limit, self.check = names, folder, limit, check
        self.runtime = Ollama(self.name)
        if model["provider"] != self.provider or type(limit) is not int or not 0 < limit <= 8:
            raise ValueError("Invalid local trial limits")
        self.folder.mkdir(mode=0o700, exist_ok=True)

    def set_sheet(self, sheet: int, pdf: Path):
        """Bind the one-based label lookup to this render's PDF and full-size preview."""
        if not self.grounding:
            return
        self.sheet = None
        manifest = json.loads((pdf.parent / "run.json").read_bytes())
        hashes = manifest["sha256"]
        raw = pdf.read_bytes()
        if digest_bytes(raw) != hashes["atlas.pdf"]:
            raise ValueError("Grounding PDF changed")
        clearance = manifest.get("versions", {}).get("road_clearance")
        backed = clearance in BACKED_VERSIONS
        positions = _positions(raw, sheet, set(self.names.values()), clearance=clearance)
        self.sheet = (sheet, hashes[f"page-{sheet:02}.png"], hashes["atlas.pdf"], backed, positions)

    def answer(self, request, png, deadline):
        if request["role"] not in ("critic", "repair") or (request["role"] == "critic") != bool(png):
            raise ValueError("Unsupported trial role or image")
        if request["image_sha256"] != (digest_bytes(png) if png else None):
            raise ValueError("Sheet changed")
        pin, runtime = revision(self.name)
        if pin != self.revision:
            raise ValueError("Installed revision differs from approval")
        self.runtime.revision = runtime
        context = {}
        positions = None
        backed = False
        if self.grounding:
            context["grounding"] = self.grounding
            if png:
                if self.sheet is None or self.sheet[:2] != (request["input"]["sheet"], request["image_sha256"]):
                    raise ValueError("Critic image differs from the grounded sheet")
                _, _, context["pdf_sha256"], backed, positions = self.sheet
                context["names_sha256"] = digest(self.names)
        wire = _wire(request, self.names, positions=positions)
        if backed:
            # Check the actual eligible targets after filtering duplicates, before reserving a call.
            expected = len(request["input"]["stops"])
            located = len(wire["input"]["label_centers_percent"])
            if located != expected:
                raise ValueError(f"Sheet {request['input']['sheet']} grounded {located} of {expected} stop names")
        preview = _preview(png)
        self.check()
        key = digest(request)
        receipt = dict(request_sha256=key, role=request["role"], wire=wire, runtime_sha256=runtime,
                       name=self.name, provider=self.provider, revision=pin, image_sha256=request["image_sha256"],
                       preview_sha256=digest_bytes(preview) if preview else None, **context)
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
            decoded = _decode(request, wire, answer, names=self.names if self.grounding else None)
            if not ContractValidator(request["schema"]).is_valid(decoded):
                raise ValueError("Invalid decoded local answer")
        except ValueError as exc:
            raise ValueError(f"Reserved call {key} has an invalid answer. Preserve the trial directory "
                             "and inspect the response. No inference will be repeated.") from exc
        if self.grounding:
            identity = dict(identity, grounding=self.grounding)
        return dict(identity, revision=pin, runtime_sha256=runtime, transport_sha256=digest(receipt)), decoded
