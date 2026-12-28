"""Aplikasi REST Recaps (uvicorn app.main:app)."""

import time
from typing import Literal

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.body_limits import RequestBodyLimitMiddleware
from app.config import get_settings
from app.db import SessionLocal
from app.deps import client_ip
from app.errors import ApiError
from app.observability import (
    client_errors,
    configure_logging,
    errors_total,
    get_logger,
    http_request_duration,
    init_sentry,
    new_request_id,
    request_id_ctx,
)
from app.routers import (
    account_llm,
    ask,
    auth,
    billing,
    corrections,
    kb,
    meetings,
    notes,
    settings,
    storage_local,
)
from app.services.state import hit_rate_limit, record_throttle

configure_logging()
init_sentry()
log = get_logger("recaps.api")

app = FastAPI(title="Recaps API", version="0.1.0")

_settings = get_settings()
app.add_middleware(RequestBodyLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID",
                   "X-Recaps-AI-Key", "X-Recaps-AI-Model"],
)


def _error_body(code: str, message: str) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id_ctx.get() or new_request_id(),
        }
    }


@app.exception_handler(ApiError)
async def api_error_handler(_request: Request, exc: ApiError):
    errors_total.labels(code=exc.code).inc()
    return JSONResponse(
        status_code=exc.status, content=_error_body(exc.code, exc.message)
    )


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, _exc: RequestValidationError):
    errors_total.labels(code="validation_error").inc()
    return JSONResponse(
        status_code=422,
        content=_error_body("validation_error", "Permintaan tidak valid."),
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_request: Request, exc: StarletteHTTPException):
    code = {
        401: "not_authenticated",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        413: "file_too_large",
        429: "rate_limited",
    }.get(exc.status_code, "internal_error")
    errors_total.labels(code=code).inc()
    message = exc.detail if isinstance(exc.detail, str) else "Terjadi kesalahan."
    if exc.status_code == 404:
        message = "Tidak ditemukan."
    return JSONResponse(status_code=exc.status_code, content=_error_body(code, message))


@app.exception_handler(Exception)
async def unhandled_handler(_request: Request, exc: Exception):
    log.exception("unhandled_error")
    errors_total.labels(code="internal_error").inc()
    return JSONResponse(
        status_code=500,
        content=_error_body("internal_error", "Ada yang salah di sisi kami."),
    )


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    settings = get_settings()
    request_id = new_request_id()
    token = request_id_ctx.set(request_id)
    started = time.perf_counter()

    # CSRF dasar: request pengubah data dengan cookie hanya JSON dari origin dikenal.
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin not in settings.allowed_origins:
            request_id_ctx.reset(token)
            return JSONResponse(
                status_code=403,
                content=_error_body("forbidden_origin", "Origin tidak diizinkan."),
            )
        content_type = request.headers.get("content-type", "")
        exempt = request.url.path.startswith("/api/v1/storage/")
        has_body = bool(request.headers.get("transfer-encoding")) or request.headers.get(
            "content-length", "0",
        ).strip() not in ("", "0")
        media_type = content_type.split(";")[0].strip().lower()
        if (request.method == "PUT" and request.url.path.startswith("/api/v1/device/notes/")
                and media_type == "multipart/form-data" and origin in settings.allowed_origins):
            exempt = True
        if has_body and not exempt and media_type != "application/json":
            request_id_ctx.reset(token)
            return JSONResponse(
                status_code=415,
                content=_error_body(
                    "unsupported_media_type", "Content-Type harus application/json."
                ),
            )

    try:
        response = await call_next(request)
    finally:
        latency_ms = int((time.perf_counter() - started) * 1000)
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
    http_request_duration.labels(
        route=route_path, method=request.method, status=str(response.status_code)
    ).observe(latency_ms / 1000.0)
    if response.status_code == 429:
        await run_in_threadpool(record_throttle, client_ip(request), route_path, request_id)
    log.info(
        "http_request",
        route=route_path,
        method=request.method,
        status=response.status_code,
        latency_ms=latency_ms,
    )
    request_id_ctx.reset(token)
    return response


app.include_router(auth.router)
app.include_router(account_llm.router)
app.include_router(corrections.router)
app.include_router(settings.router)
app.include_router(meetings.router)
app.include_router(ask.router)
app.include_router(notes.router)
app.include_router(kb.router)
app.include_router(billing.router)
app.include_router(storage_local.router)


@app.post("/api/v1/client-errors/{kind}", status_code=204)
def client_failure(kind: Literal["render", "runtime", "promise"], request: Request):
    if request.headers.get("origin") not in get_settings().allowed_origins:
        return Response(status_code=403)
    if not hit_rate_limit("rl:client-errors:" + client_ip(request), 30, 60):
        return Response(status_code=429)
    client_errors.labels(kind=kind).inc()
    return Response(status_code=204)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    settings = get_settings()
    checks: dict[str, bool] = {}
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        checks["database"] = False
    from app.services.state import redis_ready

    if settings.redis_url:
        checks["redis"] = redis_ready()
    else:
        checks["redis"] = True  # fallback in-memory, dicatat di bawah
    from app.services import storage

    checks["storage"] = storage.check_storage()
    from app.services.embed import embedding_ready, get_embedder
    from app.services.llm import llm_model_name

    if not settings.is_dev:
        try:
            checks["embedding"] = embedding_ready()
        except Exception:
            checks["embedding"] = False
        ready = all(checks.values())
        return JSONResponse(
            status_code=200 if ready else 503,
            content={"status": "ok" if ready else "degraded"},
            headers={"Cache-Control": "no-store"},
        )
    ready = all(checks.values())
    body = {
        "status": "ok" if ready else "degraded",
        "checks": checks,
        "embedder": get_embedder().name,
        "embed_model_configured": settings.embed_model_name,
        "llm_model_summary": llm_model_name("summary"),
        "llm_model_qa": llm_model_name("qa"),
        "asr_engine": settings.asr_engine,
        "storage_mode": "local" if settings.use_local_storage else "s3",
        "redis_mode": ("redis" if checks["redis"] else "unavailable")
        if settings.redis_url else "in-memory-fallback",
    }
    return JSONResponse(status_code=200 if ready else 503, content=body)


@app.get("/metrics")
def metrics(request: Request):
    # Hanya jaringan internal; METRICS_TOKEN opsional sebagai lapisan tambahan.
    token = get_settings().metrics_token
    if token and request.headers.get("x-metrics-token") != token:
        return JSONResponse(
            status_code=403, content=_error_body("forbidden", "Tidak diizinkan.")
        )
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)
