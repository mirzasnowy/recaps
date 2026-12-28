"""Rapat: CRUD, upload presigned, transkrip, ringkasan, events SSE."""

import asyncio
import contextlib
import json
import random
import time
import uuid

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, get_db
from app.deps import (
    client_ip,
    decode_cursor,
    get_current_user,
    get_owned_meeting,
    meeting_out,
    paginate,
)
from app.errors import ApiError, not_found, rate_limited
from app.jobs.common import save_summary
from app.models import ExtensionMeeting, Meeting, Summary, TranscriptSegment, User
from app.routers.account_llm import check_connection_rate, request_connection
from app.routers.corrections import reindex, revision, save_revision
from app.schemas import MeetingCreateIn, MeetingPatchIn, SegmentPatchIn, TaskPatchIn, UploadUrlIn
from app.services import quota, storage, uploads
from app.services.http_streams import LimitedStream, stream_slot
from app.services.llm.account import AccountLlmUnavailable, is_account_model
from app.services.queue import enqueue
from app.services.state import hit_rate_limit
from app.services.summary import summarize_segments

router = APIRouter(prefix="/api/v1/meetings", tags=["meetings"])

AUDIO_CONTENT_TYPES = {
    "audio/mpeg", "audio/mp4", "audio/wav", "audio/x-wav",
    "audio/webm", "video/mp4", "video/webm",
}


@router.post("", status_code=201)
def create_meeting(
    payload: MeetingCreateIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token_id = getattr(request.state, "extension_token_id", None)
    if token_id and (payload.source != "live" or payload.mode != "cloud"):
        raise ApiError(403, "forbidden", "Token ekstensi hanya untuk rapat live.")
    if payload.source == "upload" and payload.mode == "cloud":
        uploads.check_admission(user, request, "meeting-create")
        if not payload.allow_duplicate:
            uploads.warn_if_duplicate(db, user.id, Meeting, payload.content_fingerprint)
    elif payload.source == "live" and payload.mode == "cloud":
        if not get_settings().cloud_live_enabled:
            raise ApiError(503, "live_paused", "Rapat live cloud sedang dijeda.")
        if not hit_rate_limit(f"rl:meeting:live:ip:{client_ip(request)}", 60, 60):
            raise rate_limited()
        if not hit_rate_limit(f"rl:meeting:live:user:{user.id}", 15, 60):
            raise rate_limited()
        uploads.require_queue_capacity()
    quota.verify_ai(user)
    meeting = Meeting(
        user_id=user.id,
        title=payload.title or "Rapat tanpa judul",
        source=payload.source,
        language=payload.language,
        use_kb=payload.use_kb,
        mode=payload.mode,
        status="created",
        content_fingerprint=payload.content_fingerprint if payload.source == "upload" else None,
    )
    db.add(meeting)
    if token_id:
        db.flush()
        db.add(ExtensionMeeting(meeting_id=meeting.id, token_id=token_id))
    db.commit()
    db.refresh(meeting)
    return {"id": str(meeting.id), "status": meeting.status, **meeting_out(meeting)}


@router.get("")
def list_meetings(
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    q: str = Query(default="", max_length=300),
    status: str = "",
    mode: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Meeting).where(Meeting.user_id == user.id)
    if q.strip():
        query = query.where(Meeting.title.icontains(q.strip(), autoescape=True))
    if status == "processing":
        query = query.where(Meeting.status.not_in(["done", "failed"]))
    elif status in ("done", "failed"):
        query = query.where(Meeting.status == status)
    if mode in ("cloud", "private"):
        query = query.where(Meeting.mode == mode)
    decoded = decode_cursor(cursor)
    if decoded:
        created_at, row_id = decoded
        with contextlib.suppress(ValueError):
            query = query.where(
                tuple_(Meeting.created_at, Meeting.id) < (created_at, uuid.UUID(row_id))
            )
    rows = db.execute(
        query.order_by(Meeting.created_at.desc(), Meeting.id.desc()).limit(limit + 1)
    ).scalars().all()
    page, next_cursor = paginate(rows, limit)
    return {"items": [meeting_out(m) for m in page], "next_cursor": next_cursor}


@router.get("/{meeting_id}")
def get_meeting(
    meeting_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return meeting_out(get_owned_meeting(db, user.id, meeting_id))


@router.patch("/{meeting_id}")
def patch_meeting(
    meeting_id: str,
    payload: MeetingPatchIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    if payload.title is not None:
        meeting.title = payload.title
    if payload.language is not None:
        meeting.language = payload.language
    if payload.use_kb is not None:
        meeting.use_kb = payload.use_kb
    db.commit()
    db.refresh(meeting)
    return meeting_out(meeting)


@router.delete("/{meeting_id}")
def delete_meeting(
    meeting_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    storage.require_deletion(meeting.audio_key)
    db.delete(meeting)
    db.commit()
    return {"ok": True}


@router.post("/{meeting_id}/upload-url")
def meeting_upload_url(
    meeting_id: str,
    payload: UploadUrlIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uploads.check_admission(user, request, "meeting-sign")
    with uploads.write_lock(db):
        meeting = get_owned_meeting(db, user.id, meeting_id)
        if meeting.mode == "private":
            raise ApiError(409, "private_mode", "Rekaman Mode Privat tetap di perangkat.")
        if meeting.source != "upload" or meeting.status != "created":
            raise ApiError(409, "invalid_state", "Rapat tidak sedang menunggu unggahan.")
        if payload.content_type not in AUDIO_CONTENT_TYPES:
            raise ApiError(400, "unsupported_format", "Format file tidak didukung.")
        if payload.size_bytes > get_settings().max_upload_bytes:
            raise ApiError(413, "file_too_large", "File terlalu besar.")
        quota.verify_ai(user)
        key = f"u/{user.id}/m/{meeting.id}/original"
        uploads.reserve(db, user.id, meeting.id, "meeting", key, payload.size_bytes)
        result = uploads.signed_upload(key, payload.content_type, payload.size_bytes)
        meeting.audio_key = key
        meeting.audio_bytes = payload.size_bytes
        meeting.status = "uploading"
        db.commit()
        return result


@router.post("/{meeting_id}/complete-upload", status_code=202)
def meeting_complete_upload(
    meeting_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uploads.check_admission(user, request, "meeting-complete")
    with uploads.confirm_lock(db):
        meeting = get_owned_meeting(db, user.id, meeting_id)
        if meeting.mode == "private":
            raise ApiError(409, "private_mode", "Rekaman Mode Privat tetap di perangkat.")
        if meeting.source == "upload" and meeting.status in ("queued", "processing", "done"):
            return {"id": str(meeting.id), "status": meeting.status}
        reservation = uploads.get(db, meeting.audio_key, user.id, meeting.id, "meeting")
        db.refresh(meeting, with_for_update=True)
        if reservation.confirmed:
            return {"id": str(meeting.id), "status": meeting.status}
        if meeting.status != "uploading":
            raise ApiError(409, "invalid_state", "Upload belum dimulai.")
        actual = storage.head_size(reservation.key)
        if actual is None:
            raise ApiError(400, "upload_missing", "File belum terunggah.")
        if actual != reservation.size_bytes or actual > get_settings().max_upload_bytes:
            meeting.audio_key = None
            meeting.status = "failed"
            meeting.error_code = "unsupported_format"
            db.commit()
            raise ApiError(413, "file_too_large", "Ukuran file tidak sesuai.")
        reservation.confirmed = True
        meeting.status = "queued"
        meeting.error_code = None
        db.commit()
    enqueue("app.jobs.process_meeting.process_meeting", str(meeting.id))
    db.refresh(meeting)
    return {"id": str(meeting.id), "status": meeting.status}


@router.get("/{meeting_id}/transcript")
def get_transcript(
    meeting_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    segments = db.execute(
        select(TranscriptSegment)
        .where(
            TranscriptSegment.meeting_id == meeting.id,
            TranscriptSegment.user_id == user.id,
        )
        .order_by(TranscriptSegment.idx)
    ).scalars().all()
    return {
        "meeting_id": str(meeting.id),
        "status": meeting.status,
        "version": revision(db, meeting.id),
        "can_correct": user.plan == "plus" and meeting.mode == "cloud",
        "segments": [
            {
                "idx": s.idx, "start_ms": s.start_ms, "end_ms": s.end_ms,
                "speaker": s.speaker, "language": s.language, "text": s.text, "edited": s.edited,
            }
            for s in segments
        ],
    }


@router.patch("/{meeting_id}/segments/{idx}")
def patch_segment(
    meeting_id: str,
    idx: int,
    payload: SegmentPatchIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    db.refresh(meeting, with_for_update=True)
    segment = db.execute(
        select(TranscriptSegment).where(
            TranscriptSegment.meeting_id == meeting.id,
            TranscriptSegment.user_id == user.id,
            TranscriptSegment.idx == idx,
        )
    ).scalar_one_or_none()
    if segment is None:
        raise not_found("Segmen")
    save_revision(db, meeting, segment, payload.text)
    reindex(db, meeting)
    db.commit()
    return {
        "idx": segment.idx, "start_ms": segment.start_ms, "end_ms": segment.end_ms,
        "speaker": segment.speaker, "text": segment.text, "edited": segment.edited,
    }


@router.get("/{meeting_id}/summary")
def get_summary(
    meeting_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    summary = db.execute(
        select(Summary).where(
            Summary.meeting_id == meeting.id, Summary.user_id == user.id
        )
    ).scalar_one_or_none()
    if summary is None:
        raise ApiError(404, "summary_not_ready", "Ringkasan belum tersedia.")
    return {
        "meeting_id": str(meeting.id),
        "version": 0 if is_account_model(summary.model) else revision(db, meeting.id),
        "summary_md": summary.summary_md,
        "action_items": summary.action_items,
        "model": summary.model,
        "prompt_version": summary.prompt_version,
    }


@router.post("/{meeting_id}/summary")
def create_llm_summary(
    meeting_id: str, request: Request, user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_connection_rate(user, "summary")
    meeting = get_owned_meeting(db, user.id, meeting_id)
    db.refresh(meeting, with_for_update=True)
    if meeting.status != "done" or meeting.mode != "cloud":
        raise ApiError(409, "summary_not_ready", "Tunggu sampai transkripsi selesai.")
    if not get_settings().cloud_ask_enabled:
        raise ApiError(503, "ask_paused", "AI cloud sedang dijeda.")
    provider = request_connection(db, user, request)
    if provider is None:
        raise ApiError(409, "ai_key_missing", "Siapkan koneksi model bahasa di Pengaturan.")
    segments = db.scalars(select(TranscriptSegment).where(
        TranscriptSegment.meeting_id == meeting.id, TranscriptSegment.user_id == user.id,
    ).order_by(TranscriptSegment.idx)).all()
    try:
        result = summarize_segments(segments, provider, language=meeting.language)
    except AccountLlmUnavailable as exc:
        raise ApiError(503, "account_llm_unavailable", str(exc)) from exc
    save_summary(db, meeting, result)
    meeting.error_code = None
    db.commit()
    return get_summary(meeting_id, user, db)


@router.patch("/{meeting_id}/tasks/{index}")
def complete_task(
    meeting_id: str, index: int, payload: TaskPatchIn,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    summary = db.scalar(
        select(Summary)
        .where(Summary.meeting_id == meeting.id, Summary.user_id == user.id)
        .with_for_update()
    )
    if not summary or not 0 <= index < len(summary.action_items):
        raise not_found("Tugas")
    items = list(summary.action_items)
    items[index] = {**items[index], "done": payload.done}
    summary.action_items = items
    db.commit()
    return items[index]


@router.get("/{meeting_id}/events", dependencies=[Depends(stream_slot)])
def meeting_events(
    meeting_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = get_owned_meeting(db, user.id, meeting_id)
    mid, uid = meeting.id, user.id

    db.close()

    def read_status():
        with SessionLocal() as session:
            return session.execute(
                select(Meeting.status, Meeting.error_code)
                .where(Meeting.id == mid, Meeting.user_id == uid)
            ).one_or_none()

    async def generate():
        last_status = None
        deadline = time.monotonic() + 120
        delay = 0.5
        while time.monotonic() < deadline:
            row = await run_in_threadpool(read_status)
            if row is None:
                yield 'event: error\ndata: {"code": "not_found"}\n\n'
                return
            status, error_code = row
            if status != last_status:
                last_status = status
                delay = 0.5
                payload = json.dumps({"status": status, "error_code": error_code})
                yield f"event: status\ndata: {payload}\n\n"
                if status in ("done", "failed"):
                    yield f"event: done\ndata: {payload}\n\n"
                    return
            interval = delay * random.uniform(0.9, 1.1)
            await asyncio.sleep(min(interval, max(0, deadline - time.monotonic())))
            delay = min(5.0, delay * 2)
        yield 'event: error\ndata: {"code": "timeout"}\n\n'

    return LimitedStream(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
