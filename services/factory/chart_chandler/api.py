"""Loopback-only draft API. No model, data acquisition, or renderer calls."""
import json
import os
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict

from .intake import propose
from .intake.request import read_requirements
from .store import DraftStore
from .runner import Runner
from .contracts import ROOT, WORKSPACE, ContractValidator, canonical, mapspec_validator


class DraftRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    spec_sha256: str
    state: str
    spec: dict[str, Any]


def create_app(schema_path: Path, db_path: Path) -> FastAPI:
    schema = json.loads(schema_path.read_text())
    ContractValidator.check_schema(schema)
    legacy = ContractValidator(schema)
    store = DraftStore(db_path)
    jobs = Runner(db_path.parent)
    app = FastAPI(title="Chart Chandler local registry", version="0.3.1",
                  docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def local_boundary(request: Request, call_next):
        # Not authentication. Run only on loopback; reject browser cross-origin writes.
        hosts = request.headers.getlist("host")
        if len(hosts) != 1 or not re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?", hosts[0]):
            return JSONResponse(status_code=403, content={"detail": "Local host only"})
        if any(h == "forwarded" or h.startswith("x-forwarded-") for h in request.headers):
            return JSONResponse(status_code=403, content={"detail": "Local host only"})
        if request.method not in {"GET", "HEAD", "OPTIONS"} and ("origin" in request.headers or "sec-fetch-site" in request.headers):
            return JSONResponse(status_code=403, content={"detail": "Browser writes require a future same-origin proxy"})
        if request.method == "POST" and request.scope["path"] in {"/v1/drafts", "/v1/briefs", "/v1/proposals", "/v1/proposal-drafts"}:
            if request.headers.get("content-type","").split(";")[0] != "application/json":
                return JSONResponse(status_code=415, content={"detail":"Expected JSON"})
            # Reject chunked or oversized writes before buffering the body.
            length = request.headers.getlist("content-length")
            if ("transfer-encoding" in request.headers or len(length) != 1
                    or not re.fullmatch("[0-9]{1,6}", length[0]) or int(length[0]) > 65536):
                return JSONResponse(status_code=413, content={"detail":"Maximum body is 64 KiB"})
            try:
                raw = await request.body()
                if len(raw) != int(length[0]):
                    raise ValueError("Invalid body length")
                if request.scope["path"] != "/v1/drafts":
                    request.state.answers = read_requirements(raw)
                else:
                    canonical(json.loads(raw))
            except (ValueError, RecursionError, OverflowError):
                return JSONResponse(status_code=422, content={"detail":"Invalid or nonfinite JSON"})
        return await call_next(request)

    @app.get("/health")
    def health():
        return {"status": "ok", "execution_enabled": False}

    @app.post("/v1/briefs")
    def brief(request: Request):
        from .agents.brief import BriefProblem, studio_draft
        payload = request.state.answers
        if not isinstance(payload, dict) or set(payload) != {"brief"}:
            raise HTTPException(422, "Supply only a brief.")
        try:
            result = studio_draft(payload["brief"], db_path.parent / "brief-answers")
        except BriefProblem as exc:
            raise HTTPException(422, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(503, "Local brief storage unavailable.") from exc
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @app.post("/v1/proposals")
    def proposal(request: Request):
        # Valid but incomplete requirements return the same questions as the CLI.
        return JSONResponse(propose(request.state.answers), headers={"Cache-Control": "no-store"})

    @app.post("/v1/proposal-drafts")
    def proposal_drafts(request: Request, version: str = "0.1"):
        from .intake.bridge import drafts
        try:
            specs = drafts(request.state.answers, version=version)
        except (ValueError, RecursionError, OverflowError) as error:
            raise HTTPException(422, str(error)[:400]) from error
        if version == "0.2":
            # Keep canonical numbers intact across JavaScript download and re-registration.
            documents = [canonical(spec).decode() for spec in specs]
            return JSONResponse({"documents": documents}, headers={"Cache-Control": "no-store"})
        return JSONResponse({"drafts": specs}, headers={"Cache-Control": "no-store"})

    @app.get("/v1/drafts", response_model=list[DraftRecord])
    def list_drafts():
        return store.list()

    @app.get("/v1/drafts/{draft_id}", response_model=DraftRecord)
    def get_draft(draft_id: str):
        result = store.get(draft_id)
        if result is None:
            raise HTTPException(404, "Draft not found")
        return result

    @app.post("/v1/drafts", response_model=DraftRecord, status_code=201)
    def create_draft(spec: dict[str, Any]):
        contract = mapspec_validator(spec, legacy=legacy)
        errors = list(contract.iter_errors(spec))
        if errors:
            raise HTTPException(422, [{"path": error.json_path, "message": error.message} for error in errors])
        try:
            return store.create(spec)
        except (ValueError, OverflowError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/v1/recent")
    def recent():
        return jobs.recent()

    @app.get("/v1/jobs/{job_id}/preview/{asset:path}")
    def preview(job_id: str, asset: str):
        if not re.fullmatch(r"[a-f0-9]{32}", job_id):
            raise HTTPException(404, "Unknown job")
        files = {"evaluation.json": "application/json", "index.html": "text/html",
                 "atlas.json": "application/json", "atlas.pdf": "application/pdf"}
        prior = re.fullmatch(r"prior-([01])/([^/]+)", asset)
        if prior:
            asset = prior[2]
        else:
            files.update({"map.png": "image/png", "data.geojson": "application/geo+json",
                          "brief.json": "application/json", "assets/licenses.txt": "text/plain"})
            if re.fullmatch(r"assets/[A-Za-z0-9_-]+\.(css|js)", asset):
                files[asset] = "text/css" if asset.endswith(".css") else "text/javascript"
        if re.fullmatch(r"page-0[1-6]\.png", asset):
            files[asset] = "image/png"
        if asset not in files:
            raise HTTPException(404, "Unknown asset")
        try:
            stage = "evaluate" if asset == "evaluation.json" else "render"
            if prior:
                stage += "-" + prior[1]
            data = jobs.artifact(job_id, stage, asset)
        except (KeyError, ValueError, OSError) as exc:
            raise HTTPException(404, "Preview unavailable") from exc
        headers = {"X-Content-Type-Options":"nosniff", "Cache-Control":"no-store"}
        if files[asset] == "text/html":
            # Opened directly, a map must not act as this API's origin. Studio sets its own policy.
            headers["Content-Security-Policy"] = "sandbox allow-scripts"
        return Response(data, media_type=files[asset], headers=headers)

    @app.get("/v1/jobs/{job_id}")
    def status(job_id: str):
        try:
            return jobs.status(job_id)
        except KeyError as exc:
            raise HTTPException(404, "Unknown job") from exc

    @app.get("/v1/jobs/{job_id}/events")
    def events(job_id: str, request: Request, after: int = 0):
        # Finite replay. EventSource reconnects with Last-Event-ID for subsequent batches.
        try:
            cursor = int(request.headers.get("last-event-id", after))
            if cursor < 0 or cursor >= 2**63:
                raise ValueError()
            rows = jobs.events(job_id, cursor)
        except KeyError as exc:
            raise HTTPException(404, "Unknown job") from exc
        except ValueError as exc:
            raise HTTPException(422, "Invalid cursor") from exc
        def stream():
            yield "retry: 1500\n\n"
            for row in rows:
                yield f"id: {row['id']}\ndata: {json.dumps(row)}\n\n"
        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control":"no-store"})

    return app


def local_app() -> FastAPI:
    root = Path(os.environ.get("CHART_CHANDLER_ROOT", WORKSPACE)).resolve()
    return create_app(ROOT / "spec/mapspec.schema.json", root / "runs/drafts.sqlite3")
