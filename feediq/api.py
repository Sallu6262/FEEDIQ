"""Serve the immutable development bundle through the shared M05 feature contract."""

import csv
import io
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from feediq.bundle import load_bundle
from feediq.features import Candidate, History, features
from feediq.media import router as media_router
from feediq.sessions import load_ranking, router

REFERENCE = Path("reports/development_baseline.json")
MAX_BYTES = 1024 * 1024
MAX_ROWS = 1000
logger = logging.getLogger("uvicorn.error")


class CandidateInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    category: int | None = Field(ge=1, le=2**63 - 1)
    duration_ms: float | None = Field(default=None, gt=0)


class RequestLimit:
    """Bound the whole HTTP body before multipart parsing, including chunked uploads."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if len(body) + len(message["body"]) > MAX_BYTES:
                response = JSONResponse({"detail": "Request exceeds 1 MiB"}, status_code=413)
                return await response(scope, receive, send)
            body.extend(message["body"])
            if not message.get("more_body"):
                break

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            data, body = bytes(body), None
            return {"type": "http.request", "body": data}

        await self.app(scope, replay, send)


def csv_candidates(stream):
    try:
        reader = csv.reader(io.StringIO(stream.read().decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        if sorted(header) not in (["category"], ["category", "duration_ms"]):
            raise HTTPException(422, "Expected category and optional duration_ms columns")
        candidates = []
        for row in reader:
            if len(candidates) >= MAX_ROWS:
                raise HTTPException(413, "CSV exceeds 1000 rows")
            try:
                fields = dict(zip(header, row, strict=True))
                category = fields["category"].strip()
                duration = fields.get("duration_ms", "").strip()
                candidates.append(CandidateInput(category=int(category) if category else None,
                                                 duration_ms=float(duration) if duration else None))
            except (ValueError, ValidationError):
                raise HTTPException(422, f"Invalid CSV record ending at line {reader.line_num}") from None
        if not candidates:
            raise HTTPException(422, "CSV needs at least one candidate")
        return candidates
    except (csv.Error, UnicodeError):
        raise HTTPException(422, "Expected a UTF-8 CSV file") from None


def create_app(directory=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.bundle = None
        app.state.version = None
        try:
            path = directory or os.getenv("FEEDIQ_MODEL_DIR")
            if path is None:
                path = Path("artifacts/models") / json.loads(REFERENCE.read_text())["bundle_id"]
            path = Path(path)
            app.state.bundle = load_bundle(path)
            # Fix tree accumulation order for repeatable queue snapshots.
            for estimator in (app.state.bundle.classifier, app.state.bundle.regressor):
                if "n_jobs" in estimator.get_params(deep=False):
                    estimator.set_params(n_jobs=1)
            app.state.version = path.name
        except (OSError, ValueError, KeyError) as exc:
            logger.error(json.dumps({"event": "bundle_unavailable", "error_type": type(exc).__name__}))
        app.state.ranking = None
        ranking_dir = os.getenv("FEEDIQ_RANKING_DIR")
        if ranking_dir and app.state.bundle:
            try:
                app.state.ranking = load_ranking(ranking_dir)
            except (ValueError, OSError, KeyError) as exc:
                logger.error(json.dumps({"event": "ranking_unavailable", "error_type": type(exc).__name__}))
        yield
        app.state.ranking = None
        app.state.bundle = None
        app.state.version = None

    app = FastAPI(title="FeedIQ", lifespan=lifespan)
    app.include_router(router)
    app.include_router(media_router)
    app.add_middleware(RequestLimit)

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            logger.info(json.dumps({"event": "request", "method": request.method,
                                    "route": getattr(route, "path", None), "status": status,
                                    "elapsed_ms": round((perf_counter() - start) * 1000, 2),
                                    "model_version": app.state.version}))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Avoid echoing uploaded content or non-finite floats in error responses.
        return JSONResponse({"detail": [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]},
                            status_code=422)

    def bundle():
        if app.state.bundle is None:
            raise HTTPException(503, "Model unavailable")
        return app.state.bundle

    def score(candidates):
        model = bundle()
        return model.predict(features(Candidate(c.category, c.duration_ms), History(),
                                      model.population, model.schema) for c in candidates)

    @app.get("/health")
    def health():
        bundle()
        return {"ready": True, "model_version": app.state.version}

    @app.get("/model-info")
    def model_info():
        manifest = bundle().manifest
        return {"model_version": app.state.version, "validation_metrics": manifest["validation_metrics"],
                "model_sha256": manifest["model_sha256"], "runtime": manifest["runtime"]}

    @app.post("/predict")
    def predict(candidate: CandidateInput):
        return {"model_version": app.state.version, **score([candidate])[0]}

    @app.post("/predict-batch")
    def predict_batch(file: UploadFile):
        bundle()
        return {"model_version": app.state.version, "predictions": score(csv_candidates(file.file))}

    return app


app = create_app()
