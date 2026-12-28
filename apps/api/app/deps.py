"""Dependency pengguna aktif dan helper otorisasi (Bagian 8.4 dan 8.7).

Semua akses data memfilter user_id; data orang lain selalu 404.
"""

import base64
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import ApiError, not_found, unauthorized
from app.models import ApiToken, Document, ExtensionMeeting, Meeting, QaLog, SessionRow, User
from app.observability import user_id_ctx
from app.services.registration import expired
from app.services.security import token_digest


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


TOKEN_LIFETIME = timedelta(days=30)
EXTENSION_ROUTES = {
    "/api/v1/meetings", "/api/v1/consents", "/api/v1/live/ws-ticket",
    "/api/v1/meetings/{meeting_id}/ask",
}


def check_extension_meeting(request: Request, db: Session, meeting_id) -> None:
    token_id = getattr(request.state, "extension_token_id", None)
    if token_id:
        binding = db.get(ExtensionMeeting, meeting_id)
        if binding is None or binding.token_id != token_id:
            raise not_found()


def _active_user(db: Session, user_id) -> User | None:
    user = db.get(User, user_id)
    return user if user is not None and not expired(user) else None


def email_verification_required(user: User) -> bool:
    settings = get_settings()
    return bool(not user.is_internal and not user.email_verified_at
                and (not settings.is_dev or settings.smtp_host))


def require_verified_email(user: User) -> None:
    if email_verification_required(user):
        raise ApiError(403, "email_verification_required", "Cek email untuk memverifikasi akunmu.")


def authenticate(db: Session, request: Request) -> User | None:
    settings = get_settings()
    raw = request.cookies.get(settings.session_cookie_name)
    if raw and "authorization" not in request.headers:
        row = db.execute(
            select(SessionRow).where(SessionRow.token_hash == token_digest(raw))
        ).scalar_one_or_none()
        if row is not None and _aware(row.expires_at) > datetime.now(UTC):
            request.state.authenticated_at = _aware(row.created_at)
            request.state.session_id = row.id
            return _active_user(db, row.user_id)
        return None
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        raw_token = auth[7:].strip()
        row = db.execute(
            select(ApiToken).where(ApiToken.token_hash == token_digest(raw_token))
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if row and row.revoked_at is None and _aware(row.created_at) + TOKEN_LIFETIME > now:
            route = getattr(request.scope.get("route"), "path", "")
            if request.method != "POST" or route not in EXTENSION_ROUTES:
                raise ApiError(403, "forbidden", "Token ekstensi hanya untuk rapat live.")
            request.state.extension_token_id = row.id
            row.last_used_at = now
            db.commit()
            return _active_user(db, row.user_id)
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = authenticate(db, request)
    if user is None:
        raise unauthorized()
    require_verified_email(user)
    user_id_ctx.set(str(user.id))
    return user


def client_ip(request: Request) -> str:
    # Only the ASGI server may resolve forwarded addresses from trusted proxies.
    return request.client.host if request.client else "unknown"


# --- Akses data terfilter pemilik ---
def get_owned_meeting(db: Session, user_id: uuid.UUID, meeting_id: str) -> Meeting:
    try:
        mid = uuid.UUID(meeting_id)
    except (ValueError, AttributeError):
        raise not_found("Rapat") from None
    row = db.execute(
        select(Meeting).where(Meeting.id == mid, Meeting.user_id == user_id)
    ).scalar_one_or_none()
    if row is None:
        raise not_found("Rapat")
    return row


def get_owned_document(db: Session, user_id: uuid.UUID, document_id: str) -> Document:
    try:
        did = uuid.UUID(document_id)
    except (ValueError, AttributeError):
        raise not_found("Dokumen") from None
    row = db.execute(
        select(Document).where(Document.id == did, Document.user_id == user_id)
    ).scalar_one_or_none()
    if row is None:
        raise not_found("Dokumen")
    return row


def get_owned_qa(db: Session, user_id: uuid.UUID, qa_id: int) -> QaLog:
    row = db.execute(
        select(QaLog).where(QaLog.id == qa_id, QaLog.user_id == user_id)
    ).scalar_one_or_none()
    if row is None:
        raise not_found("Pertanyaan")
    return row


def get_owned_token(db: Session, user_id: uuid.UUID, token_id: str) -> ApiToken:
    try:
        tid = uuid.UUID(token_id)
    except (ValueError, AttributeError):
        raise not_found("Token") from None
    row = db.execute(
        select(ApiToken).where(ApiToken.id == tid, ApiToken.user_id == user_id)
    ).scalar_one_or_none()
    if row is None:
        raise not_found("Token")
    return row


# --- Paginasi kursor ---
def encode_cursor(created_at: datetime, row_id) -> str:
    raw = f"{created_at.isoformat()}|{row_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str | None) -> tuple[datetime, str] | None:
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        iso, row_id = raw.rsplit("|", 1)
        return datetime.fromisoformat(iso), row_id
    except Exception:
        return None


def paginate(rows: list, limit: int) -> tuple[list, str | None]:
    """rows sudah terurut created_at DESC, id DESC dan diambil limit+1."""
    if len(rows) > limit:
        page = rows[:limit]
        last = page[-1]
        return page, encode_cursor(last.created_at, last.id)
    return rows, None


# --- Serialisasi ---
def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return _aware(value).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def user_out(user: User) -> dict:
    return {
        "has_password": bool(user.password_hash),
        "id": str(user.id),
        "email": user.email,
        "plan": user.plan,
        "default_mode": user.default_mode,
        "profile_text": user.profile_text,
        "audio_retention_days": user.audio_retention_days,
        "transcript_retention_days": user.transcript_retention_days,
        "email_verified": user.email_verified_at is not None,
        "created_at": iso(user.created_at),
    }


def _audio_url(meeting: Meeting) -> str | None:
    if not meeting.audio_key:
        return None
    from app.services import storage

    try:
        return storage.presigned_get_url(meeting.audio_key)
    except Exception:
        return None


def meeting_out(meeting: Meeting) -> dict:
    return {
        "id": str(meeting.id),
        "title": meeting.title,
        "source": meeting.source,
        "mode": meeting.mode,
        "language": meeting.language,
        "status": meeting.status,
        "error_code": meeting.error_code,
        "audio_bytes": meeting.audio_bytes,
        "duration_sec": meeting.duration_sec,
        "use_kb": meeting.use_kb,
        "has_audio": meeting.audio_key is not None,
        "audio_url": _audio_url(meeting),
        "created_at": iso(meeting.created_at),
        "updated_at": iso(meeting.updated_at),
    }


def document_out(document: Document) -> dict:
    return {
        "id": str(document.id),
        "filename": document.filename,
        "status": document.status,
        "bytes": document.bytes,
        "error_code": document.error_code,
        "created_at": iso(document.created_at),
        "updated_at": iso(document.updated_at),
    }
