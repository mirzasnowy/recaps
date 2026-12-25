"""Profil, ekspor/hapus data, token extension, consents, usage."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import (
    client_ip,
    document_out,
    get_current_user,
    get_owned_meeting,
    get_owned_token,
    iso,
    meeting_out,
    user_out,
)
from app.errors import ApiError, rate_limited
from app.models import (
    ApiToken,
    CloudNote,
    Consent,
    DocChunk,
    Document,
    Meeting,
    QaLog,
    Summary,
    TranscriptSegment,
    UsageEvent,
    User,
)
from app.plans import plan_for
from app.schemas import ApiTokenCreateIn, ConsentIn, DeleteMeIn, MePatchIn, WsTicketIn
from app.services import quota, storage
from app.services.security import new_token, token_digest, verify_password
from app.services.state import hit_rate_limit, live_active_count

router = APIRouter(prefix="/api/v1", tags=["settings"])


@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return {"user": user_out(user)}


@router.patch("/me")
def patch_me(
    payload: MePatchIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.profile_text is not None:
        user.profile_text = payload.profile_text
    if payload.default_mode is not None:
        user.default_mode = payload.default_mode
    if payload.audio_retention_days is not None:
        user.audio_retention_days = payload.audio_retention_days
    if payload.clear_transcript_retention:
        user.transcript_retention_days = None
    elif payload.transcript_retention_days is not None:
        user.transcript_retention_days = payload.transcript_retention_days
    db.commit()
    db.refresh(user)
    return {"user": user_out(user)}


def _collect_storage_keys(db: Session, user_id) -> list[str]:
    keys = [
        m.audio_key
        for m in db.execute(select(Meeting).where(Meeting.user_id == user_id)).scalars()
        if m.audio_key
    ]
    keys += [
        d.file_key
        for d in db.execute(select(Document).where(Document.user_id == user_id)).scalars()
        if d.file_key
    ]
    keys += [k for k in db.scalars(select(CloudNote.audio_key).where(
        CloudNote.user_id == user_id)) if k]
    return keys


def _delete_user_data(db: Session, user: User) -> None:
    # Objek storage dulu, baru baris database (Bagian 6).
    for key in _collect_storage_keys(db, user.id):
        storage.delete_object(key)
    for model in (CloudNote, QaLog, Consent, UsageEvent, Document, Meeting, ApiToken):
        db.execute(delete(model).where(model.user_id == user.id))
    db.commit()


def confirm_removal(
    request: Request, payload: DeleteMeIn, user: User = Depends(get_current_user),
) -> User:
    if not request.cookies.get(get_settings().session_cookie_name):
        raise ApiError(403, "forbidden", "Masuk kembali melalui browser.")
    if not hit_rate_limit(f"rl:remove:{user.id}", 5, 300):
        raise rate_limited()
    if user.password_hash:
        if not payload.password or not verify_password(user.password_hash, payload.password):
            raise ApiError(403, "invalid_credentials", "Kata sandi salah.")
    elif payload.email != user.email:
        raise ApiError(403, "validation_error", "Masukkan alamat email akunmu.")
    return user


@router.delete("/me/data")
def delete_my_data(user: User = Depends(confirm_removal), db: Session = Depends(get_db)):
    _delete_user_data(db, user)
    user.profile_text = ""
    db.commit()
    return {"ok": True}


@router.delete("/me")
def delete_me(
    response: Response,
    user: User = Depends(confirm_removal),
    db: Session = Depends(get_db),
):
    _delete_user_data(db, user)
    db.delete(user)
    db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return {"ok": True}


@router.get("/me/export")
def export_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    meetings = db.execute(
        select(Meeting).where(Meeting.user_id == user.id).order_by(Meeting.created_at)
    ).scalars().all()
    meeting_items = []
    for meeting in meetings:
        segments = db.execute(
            select(TranscriptSegment)
            .where(TranscriptSegment.meeting_id == meeting.id)
            .order_by(TranscriptSegment.idx)
        ).scalars().all()
        summary = db.get(Summary, meeting.id)
        meeting_items.append(
            {
                **meeting_out(meeting),
                "segments": [
                    {
                        "idx": s.idx, "start_ms": s.start_ms, "end_ms": s.end_ms,
                        "speaker": s.speaker, "text": s.text, "edited": s.edited,
                    }
                    for s in segments
                ],
                "summary": (
                    {
                        "summary_md": summary.summary_md,
                        "action_items": summary.action_items,
                        "model": summary.model,
                    }
                    if summary
                    else None
                ),
            }
        )
    documents = db.execute(
        select(Document).where(Document.user_id == user.id).order_by(Document.created_at)
    ).scalars().all()
    document_items = []
    for document in documents:
        chunks = db.execute(
            select(DocChunk)
            .where(DocChunk.document_id == document.id)
            .order_by(DocChunk.chunk_index)
        ).scalars().all()
        document_items.append(
            {
                **document_out(document),
                "chunks": [
                    {"chunk_index": c.chunk_index, "page": c.page, "text": c.text}
                    for c in chunks
                ],
            }
        )
    qa_logs = db.execute(
        select(QaLog).where(QaLog.user_id == user.id).order_by(QaLog.created_at)
    ).scalars().all()
    usage = db.execute(
        select(UsageEvent).where(UsageEvent.user_id == user.id).order_by(UsageEvent.id)
    ).scalars().all()
    consents = db.execute(
        select(Consent).where(Consent.user_id == user.id).order_by(Consent.id)
    ).scalars().all()
    return {
        "exported_at": iso(datetime.now(UTC)),
        "user": user_out(user),
        "meetings": meeting_items,
        "saved_notes": [
            {"id": str(note.id), "title": note.title, **note.content,
             "audio_bytes": note.audio_bytes}
            for note in db.scalars(select(CloudNote).where(CloudNote.user_id == user.id))
        ],
        "documents": document_items,
        "qa_logs": [
            {
                "id": q.id,
                "meeting_id": str(q.meeting_id) if q.meeting_id else None,
                "question": q.question,
                "answer": q.answer,
                "citations": q.citations,
                "feedback": q.feedback,
                "created_at": iso(q.created_at),
            }
            for q in qa_logs
        ],
        "usage_events": [
            {
                "kind": u.kind, "amount": float(u.amount),
                "cost_usd": float(u.cost_usd), "created_at": iso(u.created_at),
            }
            for u in usage
        ],
        "consents": [
            {"kind": c.kind, "version": c.version, "accepted_at": iso(c.accepted_at)}
            for c in consents
        ],
    }


# --- Token extension ---
def _token_out(token: ApiToken) -> dict:
    return {
        "id": str(token.id),
        "name": token.name,
        "last_used_at": iso(token.last_used_at),
        "revoked_at": iso(token.revoked_at),
        "created_at": iso(token.created_at),
    }


@router.post("/api-tokens", status_code=201)
def create_api_token(
    payload: ApiTokenCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw = new_token()
    token = ApiToken(user_id=user.id, name=payload.name, token_hash=token_digest(raw))
    db.add(token)
    db.commit()
    db.refresh(token)
    # Token mentah ditampilkan sekali saja.
    return {**_token_out(token), "token": raw}


@router.get("/api-tokens")
def list_api_tokens(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tokens = db.execute(
        select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.created_at)
    ).scalars().all()
    return {"items": [_token_out(t) for t in tokens]}


@router.get("/api-tokens/{token_id}")
def get_api_token(
    token_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return _token_out(get_owned_token(db, user.id, token_id))


@router.delete("/api-tokens/{token_id}")
def revoke_api_token(
    token_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    token = get_owned_token(db, user.id, token_id)
    if token.revoked_at is None:
        token.revoked_at = datetime.now(UTC)
        db.commit()
    return {"ok": True}


# --- Consents ---
@router.post("/consents", status_code=201)
def create_consent(
    payload: ConsentIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting_id = None
    if payload.meeting_id:
        meeting_id = get_owned_meeting(db, user.id, payload.meeting_id).id
    consent = Consent(
        user_id=user.id, kind=payload.kind, version=payload.version,
        meeting_id=meeting_id,
    )
    db.add(consent)
    db.commit()
    db.refresh(consent)
    return {
        "id": consent.id, "kind": consent.kind, "version": consent.version,
        "meeting_id": str(consent.meeting_id) if consent.meeting_id else None,
        "accepted_at": iso(consent.accepted_at),
    }


@router.get("/consents")
def list_consents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Consent).where(Consent.user_id == user.id).order_by(Consent.id)
    ).scalars().all()
    return {
        "items": [
            {
                "id": c.id, "kind": c.kind, "version": c.version,
                "meeting_id": str(c.meeting_id) if c.meeting_id else None,
                "accepted_at": iso(c.accepted_at),
            }
            for c in rows
        ]
    }


# --- Usage ---
@router.get("/usage")
def get_usage(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = plan_for(user.plan)
    month_start = quota.month_start_utc()
    cost = float(
        db.execute(
            select(func.coalesce(func.sum(UsageEvent.cost_usd), 0)).where(
                UsageEvent.user_id == user.id,
                UsageEvent.created_at >= month_start,
            )
        ).scalar_one()
    )
    asks_today = quota.requests_used(db, user)
    doc_count, doc_bytes = db.execute(
        select(func.count(Document.id), func.coalesce(func.sum(Document.bytes), 0)).where(
            Document.user_id == user.id
        )
    ).one()
    return {
        "plan": user.plan,
        "period_start": iso(month_start),
        "introductory": quota.introductory(db, user),
        "verification_required": quota.needs_verification(user),
        "minutes_used": round(quota.minutes_used(db, user.id), 2),
        "minutes_limit": plan["minutes_per_month"],
        "max_meeting_minutes": plan["max_meeting_minutes"],
        "asks_today": int(asks_today),
        "asks_per_day": plan["asks_per_day"],
        "asks_limit": plan["asks_per_day"],
        "documents": int(doc_count),
        "docs_count": int(doc_count),
        "documents_limit": plan["max_docs"],
        "docs_limit": plan["max_docs"],
        "kb_bytes": int(doc_bytes),
        "kb_bytes_limit": plan["max_kb_bytes"],
        "live_sessions_active": live_active_count(str(user.id)),
        "live_sessions_limit": plan["live_sessions"],
        "cost_usd_month": round(cost, 6),
    }


# --- Tiket WebSocket live ---
@router.post("/live/ws-ticket")
def create_ws_ticket(
    payload: WsTicketIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.state import create_ws_ticket as make_ticket

    if not hit_rate_limit(f"rl:ws-ticket:{user.id}", 30, 60) or not hit_rate_limit(
        f"rl:ws-ticket:ip:{client_ip(request)}", 120, 60
    ):
        raise rate_limited()
    meeting = get_owned_meeting(db, user.id, payload.meeting_id)
    if meeting.mode == "private":
        raise ApiError(409, "private_mode", "Rekaman Mode Privat tetap di perangkat.")
    if meeting.source != "live":
        raise ApiError(409, "invalid_state", "Rapat ini bukan rapat live.")
    if meeting.status in ("queued", "done", "failed"):
        raise ApiError(409, "invalid_state", "Rapat sudah selesai.")
    consent = db.scalar(select(Consent.id).where(
        Consent.meeting_id == meeting.id,
        Consent.user_id == user.id,
        Consent.kind == "recording_notice",
    ).limit(1))
    if consent is None:
        raise ApiError(403, "recording_consent_required", "Konfirmasi persetujuan peserta dulu.")
    ticket = make_ticket(str(user.id), str(meeting.id), ttl_sec=30)
    settings = get_settings()
    ws_url = settings.public_ws_url or "/ws/live"
    return {"ticket": ticket, "ws_url": f"{ws_url}?ticket={ticket}", "expires_in": 30}
