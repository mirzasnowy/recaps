"""structlog JSON, request_id, metrik Prometheus (Bagian 14), Sentry opsional.

Dilarang mencatat isi transkrip/pertanyaan/jawaban/dokumen/token/password.
"""

import contextvars
import logging
import sys
import uuid

import structlog
from prometheus_client import Counter, Gauge, Histogram

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default=""
)
user_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("user_id", default="")

_configured = False


def _add_context(_logger, _method, event_dict):
    if request_id_ctx.get():
        event_dict["request_id"] = request_id_ctx.get()
    if user_id_ctx.get():
        event_dict["user_id"] = user_id_ctx.get()
    return event_dict


def configure_logging() -> None:
    global _configured
    if _configured:
        return
    _configured = True
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _add_context,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(sys.stdout),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "recaps"):
    configure_logging()
    return structlog.get_logger(name)


def new_request_id() -> str:
    return uuid.uuid4().hex


# --- Metrik Bagian 14.2 ---
http_request_duration = Histogram(
    "http_request_duration_seconds",
    "Durasi request HTTP",
    ["route", "method", "status"],
)
asr_rtf = Histogram("asr_rtf", "Real-time factor ASR", ["engine", "mode"])
live_final_latency = Histogram(
    "live_final_latency_seconds", "Jeda akhir ucapan sampai final terkirim"
)
live_sessions_active = Gauge("live_sessions_active", "Sesi live aktif")
queue_length = Gauge("queue_length", "Panjang antrean job", ["queue"])
qa_stage_seconds = Histogram("qa_stage_seconds", "Latency tahap Q&A", ["stage"])
llm_tokens_total = Counter("llm_tokens_total", "Token LLM", ["direction", "model"])
llm_cost_usd_total = Counter("llm_cost_usd_total", "Estimasi biaya LLM (USD)", ["model"])
errors_total = Counter("errors_total", "Error API per kode", ["code"])
summary_parse_failures_total = Counter(
    "summary_parse_failures_total", "Kegagalan parse JSON ringkasan"
)


def init_sentry() -> None:
    from app.config import get_settings

    settings = get_settings()
    if not settings.sentry_dsn:
        return
    import sentry_sdk

    def before_send(event, _hint):
        # Buang body/header/cookie request: tidak boleh ada isi pengguna di Sentry.
        request = event.get("request") or {}
        for key in ("data", "headers", "cookies", "query_string"):
            request.pop(key, None)
        event["request"] = request
        return event

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        release=settings.release or None,
        send_default_pii=False,
        before_send=before_send,
        traces_sample_rate=0.0,
    )
