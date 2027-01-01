"""Stateless, structured turns. No model receives tool access or a registry handle."""
import base64
import hashlib
import json
import re
from http.client import HTTPConnection, HTTPException
from time import monotonic

from ..contracts import ContractValidator, canonical, digest
from ..intake.request import read_requirements


def remaining(deadline):
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise TimeoutError("AI proof time budget exhausted")
    return seconds


def _local(path, deadline, body=None):
    # Fixed loopback address, no proxy, redirects, credentials or model pulls.
    client = HTTPConnection("127.0.0.1", 11434, timeout=min(120, remaining(deadline)))
    try:
        client.request("POST" if body else "GET", path, canonical(body) if body else None,
                       {"Content-Type": "application/json"})
        response = client.getresponse()
        raw = response.read(262145)
        if response.status != 200 or len(raw) > 262144:
            raise ValueError(f"Local model request failed (HTTP {response.status})")
        result = json.loads(raw)
        if not isinstance(result, dict) or "error" in result:
            raise ValueError("Invalid local model response")
        return result
    except (HTTPException, OSError) as exc:
        raise ValueError("Local model unavailable or timed out") from exc
    finally:
        client.close()


class Ollama:
    def __init__(self, name):
        self.name = name
        self.revision = None
        self.vision = False

    def _check(self, deadline, vision):
        tags = _local("/api/tags", deadline)["models"]
        match = next((m for m in tags if m["name"] == self.name), None)
        if (not match or match.get("remote_host") or match.get("remote_model")
                or "cloud" in self.name.lower() or not match.get("size")
                or not re.fullmatch("[0-9a-f]{64}", match["digest"])):
            raise ValueError("Choose an installed local Ollama model by exact name and tag")
        if self.revision and match["digest"] != self.revision:
            raise ValueError("Local model changed during this run")
        self.revision = match["digest"]
        self.family = match.get("details", {}).get("family")
        if vision and not self.vision:
            # Ollama documents capabilities on this endpoint, not in the model list.
            # The digest is pinned above, so one lookup covers the whole run.
            details = _local("/api/show", deadline, dict(model=self.name))
            if "vision" not in (details.get("capabilities") or []):
                raise ValueError("Critic requires an installed vision model")
            self.vision = True

    def resume(self, identity):
        """Pin the weights that gave an earlier answer in this run."""
        if self.revision and identity["revision"] != self.revision:
            raise ValueError("Local model changed during this run")
        self.revision = identity["revision"]

    def _decode(self, answer, complete):
        if not complete:
            raise ValueError("Incomplete or unexpected model reply")
        return read_requirements(answer.encode())

    def answer(self, request, png, deadline):
        self._check(deadline, bool(png))
        content = json.dumps(request["input"], ensure_ascii=False)
        system = request["instructions"] + "\nReturn JSON matching " + json.dumps(request["schema"])
        options = dict(temperature=0, num_ctx=4096, num_predict=512)
        body = dict(model=self.name, stream=False, think=False, format=request["schema"], options=options)
        images = [base64.b64encode(png).decode("ascii")] if png else []
        if self.family == "qwen3vl":
            # Some local Qwen3-VL templates spend the entire response budget on
            # reasoning even with think=false. Start at the structured answer.
            content = content.replace("<|", r"\u003c|").replace("[img-", r"\u005bimg-")
            image = "<|vision_start|>[img-0]<|vision_end|>" if png else ""
            prompt = (f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n"
                      f"{image}{content}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
            body.update(prompt=prompt, raw=True, images=images)
            result = _local("/api/generate", deadline, body)
            answer = result.get("response")
        else:
            body["messages"] = [dict(role="system", content=system),
                                dict(role="user", content=content, images=images)]
            result = _local("/api/chat", deadline, body)
            answer = result.get("message", {}).get("content")
        if (result.get("model") != self.name or not isinstance(answer, str)
                or result.get("message", {}).get("tool_calls")):
            raise ValueError("Incomplete or unexpected model reply")
        self._check(deadline, bool(png))
        return (dict(provider="ollama", name=self.name, revision=self.revision, options=options,
                     payload_sha256=digest(body)), self._decode(answer, result.get("done_reason") == "stop"))


class Waiting(ValueError):
    """One external turn is ready for a fresh conversation."""


class Exchange:
    def __init__(self, directory):
        self.directory = directory

    def answer(self, request, png, deadline):
        key = digest(request)
        folder = self.directory / f"{request['role']}-{key}"
        if not folder.exists():
            folder.mkdir(mode=0o700, parents=True)
            (folder / "request.json").write_bytes(canonical(request))
            if png:
                (folder / "sheet.png").write_bytes(png)
        if (folder.is_symlink() or (folder / "request.json").read_bytes() != canonical(request)
                or (png and (folder / "sheet.png").read_bytes() != png)):
            raise ValueError("Exchange packet changed")
        reply = folder / "reply.json"
        if not reply.exists():
            raise Waiting(f"Provide a reply in {reply} for request {key}")
        if reply.is_symlink() or not reply.is_file():
            raise ValueError("Expected a regular reply file")
        with reply.open("rb") as stream:
            envelope = read_requirements(stream.read(65537))
        if (not isinstance(envelope, dict) or set(envelope) != {"request_sha256", "model", "answer"}
                or envelope["request_sha256"] != key or not isinstance(envelope["model"], str)
                or not 1 <= len(envelope["model"].strip()) <= 120):
            raise ValueError("Expected reply bound to this request and a model name")
        return dict(provider="exchange", name=envelope["model"], attribution="unverified"), envelope["answer"]


def ask(model, role, instructions, inputs, schema, log, deadline, png=None, *, scope=None):
    remaining(deadline)
    request = dict(version="advice-1", role=role, instructions=instructions, input=inputs,
                   schema=schema, image_sha256=hashlib.sha256(png).hexdigest() if png else None)
    if scope:
        request["scope_sha256"] = digest(scope)
    identity, answer = model.answer(request, png, deadline)
    remaining(deadline)
    if not ContractValidator(schema).is_valid(answer):
        raise ValueError(f"Invalid {role} advice")
    log.append(dict(advisory_only=True, model=identity, request=request, request_sha256=digest(request),
                    answer=answer, answer_sha256=digest(answer)))
    return answer
