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
    # Bound fields and exception tracebacks may contain source material or identifiers.
    allowed = {
        "event", "request_id", "route", "method", "status", "latency_ms", "count",
        "received_ms", "engine", "embedder", "event_type", "job", "reason",
    }
    return {key: value for key, value in event_dict.items() if key in allowed}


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
client_errors = Counter("frontend_errors_total", "Browser failures by category", ["kind"])
errors_total = Counter("errors_total", "Error API per kode", ["code"])
summary_parse_failures_total = Counter(
    "summary_parse_failures_total", "Kegagalan parse JSON ringkasan"
)


def redact_event(event, _hint):
    # No raw URLs, exception messages, breadcrumbs, headers, tokens or user data.
    safe = {key: event[key] for key in ("event_id", "timestamp", "platform", "level",
                                       "release", "environment") if key in event}
    values = []
    for exc in (event.get("exception") or {}).get("values", []):
        frames = (exc.get("stacktrace") or {}).get("frames", [])
        values.append({
            "type": exc.get("type", "Error"),
            "stacktrace": {"frames": [
                {k: f[k] for k in ("module", "function", "lineno", "in_app") if k in f}
                for f in frames
            ]},
        })
    if not values:
        return None
    safe["exception"] = {"values": values}
    return safe


def init_sentry() -> None:
    from app.config import get_settings

    settings = get_settings()
    if not settings.sentry_dsn:
        return
    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        release=settings.release or None,
        send_default_pii=False,
        before_send=redact_event,
        include_local_variables=False,
        traces_sample_rate=0.0,
    )
