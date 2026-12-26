"""Watchdog dan cleanup retensi (Bagian 9.2, kebijakan retensi produk).

Dijalankan berkala oleh scheduler eksternal/RQ cron:
  python -m app.jobs.cleanup   (watchdog + cleanup sekali jalan)
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.db import SessionLocal
from app.models import (
    Document,
    EmailToken,
    Meeting,
    QaLog,
    SessionRow,
    Summary,
    TranscriptChunk,
    TranscriptSegment,
    UploadReservation,
    User,
)
from app.observability import get_logger
from app.services import quota, storage, uploads

log = get_logger("recaps.job.cleanup")


def watchdog() -> int:
    """Rapat processing terlalu lama ditandai failed/internal_error."""
    now = datetime.now(UTC)
    marked = 0
    with SessionLocal() as db:
        meetings = db.execute(
            select(Meeting).where(Meeting.status == "processing")
        ).scalars().all()
        stale = []
        for meeting in meetings:
            started = meeting.processing_started_at or meeting.created_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=UTC)
            limit = timedelta(hours=2)
            if meeting.duration_sec:
                limit = max(limit, timedelta(seconds=3 * meeting.duration_sec))
            if now - started > limit:
                stale.append((meeting.id, meeting.user_id))
        for meeting_id, _user_id in stale:
            meeting = db.get(Meeting, meeting_id)
            meeting.status = "failed"
            meeting.error_code = "internal_error"
            marked += 1
        db.commit()
    for meeting_id, user_id in stale:
        with SessionLocal() as db:
            quota.compensate_asr_seconds(db, user_id, meeting_id)
    if marked:
        log.warning("watchdog_marked_failed", count=marked)
    return marked


def cleanup_retention() -> dict:
    now = datetime.now(UTC)
    audio_deleted = transcripts_deleted = 0
    with SessionLocal() as db:
        users = {u.id: u for u in db.execute(select(User)).scalars().all()}
        meetings = db.execute(select(Meeting)).scalars().all()
        for meeting in meetings:
            user = users.get(meeting.user_id)
            if user is None:
                continue
            created = meeting.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=UTC)
            if (
                meeting.audio_key and meeting.status == "done"
                and now - created >= timedelta(days=user.audio_retention_days)
                and storage.delete_object(meeting.audio_key)
            ):
                meeting.audio_key = None
                audio_deleted += 1
            if (
                user.transcript_retention_days is not None
                and now - created >= timedelta(days=user.transcript_retention_days)
            ):
                # Q&A can contain verbatim transcript quotes. Delete with source text.
                db.execute(delete(QaLog).where(QaLog.meeting_id == meeting.id))
                db.execute(
                    delete(TranscriptSegment).where(
                        TranscriptSegment.meeting_id == meeting.id
                    )
                )
                db.execute(
                    delete(TranscriptChunk).where(
                        TranscriptChunk.meeting_id == meeting.id
                    )
                )
                db.execute(
                    delete(Summary).where(Summary.meeting_id == meeting.id)
                )
                transcripts_deleted += 1
        db.execute(delete(SessionRow).where(SessionRow.expires_at < now))
        db.execute(delete(EmailToken).where(EmailToken.expires_at < now))
        db.commit()
    result = {"audio_deleted": audio_deleted, "transcripts_deleted": transcripts_deleted}
    log.info("cleanup_done", **result)
    return result


def cleanup_uploads(limit: int = 40) -> int:
    """Release expired reservations. Keep records when object deletion needs retry."""
    cutoff = datetime.now(UTC) - uploads.CLEANUP_GRACE
    with SessionLocal() as db:
        keys = db.scalars(select(UploadReservation.key)
                         .where(UploadReservation.expires_at <= cutoff)
                         .order_by(UploadReservation.expires_at).limit(limit)).all()
    cleaned = 0
    for key in keys:
        with SessionLocal() as db, uploads.confirm_lock(db), db.begin():
            row = db.get(UploadReservation, key, with_for_update=True)
            if row is None:
                continue
            model = Meeting if row.kind == "meeting" else Document
            owner = db.get(model, row.resource_id, with_for_update=True)
            object_key = getattr(owner, "audio_key" if model is Meeting else "file_key", None)
            referenced = owner is not None and owner.user_id == row.user_id and object_key == key
            if row.confirmed and referenced:
                # Processing or retained content belongs to the source record now.
                db.delete(row)
            else:
                if not storage.delete_object(key):
                    continue
                if referenced and model is Meeting and owner.status == "uploading":
                    owner.audio_key = None
                    owner.audio_bytes = None
                    owner.status = "failed"
                    owner.error_code = "upload_expired"
                elif referenced and model is Document and owner.status == "queued":
                    db.delete(owner)
                db.delete(row)
            cleaned += 1
    log.info("uploads_cleanup_done", count=cleaned)
    return cleaned


if __name__ == "__main__":
    cleanup_uploads()
    watchdog()
    cleanup_retention()
