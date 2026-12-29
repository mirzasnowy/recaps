"""Admission, expiry and confirmation for direct-to-storage uploads."""

import threading
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.config import get_settings
from app.deps import client_ip
from app.errors import ApiError, rate_limited
from app.models import Document, Meeting, UploadReservation, User
from app.services import storage
from app.services.queue import require_queue_capacity
from app.services.state import hit_rate_limit

URL_SECONDS = 900
# Allow for a transfer started before its signed URL expired.
CLEANUP_GRACE = timedelta(hours=1)
_local_lock = threading.RLock()


def check_admission(user: User, request: Request, operation: str) -> None:
    if not get_settings().cloud_ingest_enabled:
        raise ApiError(503, "ingest_paused", "Unggahan cloud sedang dijeda.")
    if not hit_rate_limit(f"rl:ingest:{operation}:ip:{client_ip(request)}", 60, 60):
        raise rate_limited()
    if not hit_rate_limit(f"rl:ingest:{operation}:user:{user.id}", 15, 60):
        raise rate_limited()
    if operation in {"meeting-create", "meeting-sign", "document-note", "document-sign"}:
        require_queue_capacity()


def warn_if_duplicate(
    db: Session, user_id, model: type[Meeting] | type[Document], fingerprint: str | None,
) -> None:
    if not fingerprint:
        return
    statuses = ("queued", "processing", "done") if model is Meeting else ("queued", "indexed")
    matching = db.scalar(select(model.id).where(
        model.user_id == user_id, model.content_fingerprint == fingerprint,
        model.status.in_(statuses),
    ).limit(1))
    if matching is not None:
        raise ApiError(409, "duplicate_content", "Isi yang sama sudah ada di akunmu.")


def confirm_lock(db: Session):
    return nullcontext() if db.get_bind().dialect.name == "postgresql" else _local_lock


def signed_upload(key: str, content_type: str, size_bytes: int) -> dict:
    remote = not get_settings().use_local_storage
    return {
        "url": storage.presigned_put_url(
            key, content_type, size_bytes, URL_SECONDS, create_only=remote,
        ),
        "headers": {"Content-Type": content_type, **({"If-None-Match": "*"} if remote else {})},
        "expires_in": URL_SECONDS,
        "key": key,
    }


@contextmanager
def write_lock(db: Session):
    """Serialize baseline quota changes across API workers and confirmers."""
    if db.get_bind().dialect.name == "postgresql":
        # Transaction lock, released when the caller commits or rolls back.
        db.execute(text("SELECT pg_advisory_xact_lock(470182345091321)"))
        yield
    else:
        with _local_lock:
            yield


def reserve(db: Session, user_id, resource_id, kind: str, key: str, size_bytes: int):
    settings = get_settings()
    now = datetime.now(UTC)
    user_active = db.scalar(
        select(func.count()).select_from(UploadReservation).where(
            UploadReservation.user_id == user_id,
            UploadReservation.expires_at > now,
            UploadReservation.confirmed.is_(False),
        )
    )
    if user_active >= settings.max_active_uploads_per_user:
        raise ApiError(
            429, "upload_limit", "Terlalu banyak unggahan aktif. Selesaikan salah satunya.",
        )
    outstanding, reserved = db.execute(select(
        func.count(UploadReservation.key), func.coalesce(func.sum(UploadReservation.size_bytes), 0),
    )).one()
    if (outstanding >= settings.max_outstanding_upload_urls
            or reserved + size_bytes > settings.max_upload_reservation_bytes):
        raise ApiError(429, "upload_limit", "Antrean unggahan penuh. Coba lagi nanti.")
    row = UploadReservation(
        key=key, user_id=user_id, resource_id=resource_id, kind=kind, size_bytes=size_bytes,
        expires_at=now + timedelta(seconds=URL_SECONDS),
    )
    db.add(row)
    return row


def get(db: Session, key: str | None, user_id, resource_id, kind: str) -> UploadReservation:
    row = db.get(UploadReservation, key, with_for_update=True) if key else None
    if row is None or (row.user_id, row.resource_id, row.kind) != (user_id, resource_id, kind):
        raise ApiError(409, "upload_expired", "Tautan unggah sudah berakhir. Mulai unggahan baru.")
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if not row.confirmed and expires <= datetime.now(UTC):
        raise ApiError(409, "upload_expired", "Tautan unggah sudah berakhir. Mulai unggahan baru.")
    return row
