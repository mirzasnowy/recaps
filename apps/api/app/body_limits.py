"""Bound the bytes an HTTP handler can consume from an ASGI request."""

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import get_settings
from app.observability import new_request_id, request_id_ctx

DEFAULT_BYTES = 2 * 1024 * 1024
STRIPE_BYTES = 256 * 1024
NOTE_BYTES = 26_100_000
TOO_LARGE = "Ukuran permintaan melebihi batas."


def body_limit(method: str, path: str) -> int:
    path = path.rstrip("/")
    if method == "POST" and path == "/api/v1/billing/webhook":
        return STRIPE_BYTES
    if method == "PUT" and path.startswith("/api/v1/device/notes/"):
        return NOTE_BYTES
    if method == "PUT" and path.startswith("/api/v1/storage/"):
        settings = get_settings()
        if settings.use_local_storage:
            return settings.max_upload_bytes
    return DEFAULT_BYTES


def reject(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message,
                   "request_id": request_id_ctx.get() or new_request_id()}},
        status_code=status,
    )


class RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = body_limit(scope["method"], scope["path"])
        lengths = [value for name, value in scope["headers"] if name == b"content-length"]
        if lengths:
            if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 19:
                response = reject(400, "invalid_request", "Content-Length tidak valid.")
                await response(scope, receive, send)
                return
            if int(lengths[0]) > limit:
                await reject(413, "file_too_large", TOO_LARGE)(scope, receive, send)
                return

        consumed = 0

        async def bounded_receive():
            nonlocal consumed
            message = await receive()
            if message["type"] == "http.request":
                consumed += len(message.get("body", b""))
                if consumed > limit:
                    raise HTTPException(status_code=413, detail=TOO_LARGE)
            return message

        await self.app(scope, bounded_receive, send)
