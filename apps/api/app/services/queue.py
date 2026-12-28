"""Antrean job: RQ di Redis bila tersedia, inline/thread bila tidak.

QUEUE_MODE=auto (default): RQ bila Redis terjangkau, thread lokal bila tidak.
QUEUE_MODE=rq: paksa RQ. QUEUE_MODE=inline: jalankan sinkron di proses ini
(untuk tes dan dev kecil). Produksi memakai RQ + worker terpisah.
"""

import contextlib
import importlib
import threading

from app.config import get_settings
from app.errors import ApiError
from app.observability import get_logger, queue_length
from app.services.state import get_redis

log = get_logger("recaps.queue")

JOB_TIMEOUT_SEC = 3 * 3600


def require_queue_capacity() -> None:
    """Protect interactive requests. Existing transfers and jobs may finish."""
    settings = get_settings()
    if settings.is_dev and settings.queue_mode != "rq":
        return
    from rq import Queue

    try:
        connection = get_redis()
        if connection is not None:
            pending = Queue("default", connection=connection).count
            if pending < settings.cloud_queue_threshold:
                return
    except Exception:
        log.warning("queue_probe_failed")
    raise ApiError(503, "server_busy", "Antrean sedang sibuk. Coba lagi sebentar.")


def _resolve(path: str):
    module_name, _, func_name = path.rpartition(".")
    return getattr(importlib.import_module(module_name), func_name)


def enqueue(job_path: str, *args) -> str:
    """Masukkan job; kembalikan mode yang dipakai ('rq'|'inline'|'thread')."""
    settings = get_settings()
    mode = settings.queue_mode
    if not settings.is_dev:
        mode = "rq"
    if mode == "auto":
        mode = "rq" if get_redis() is not None else "thread"
    if mode == "rq":
        from rq import Queue, Retry

        connection = get_redis()
        if connection is None:
            raise ApiError(503, "server_busy", "Antrean belum terhubung. Coba lagi sebentar.")
        queue = Queue("default", connection=connection)
        queue.enqueue(
            job_path,
            *args,
            description=job_path,
            retry=Retry(max=2, interval=[30, 120]),
            job_timeout=JOB_TIMEOUT_SEC,
        )
        with contextlib.suppress(Exception):
            queue_length.labels(queue="default").set(len(queue))
        return "rq"
    func = _resolve(job_path)
    if mode == "inline":
        func(*args)
        return "inline"

    def _run():
        try:
            func(*args)
        except Exception:
            log.exception("inline_job_failed", job=job_path)

    threading.Thread(target=_run, daemon=True, name=f"job-{job_path}").start()
    return "thread"
