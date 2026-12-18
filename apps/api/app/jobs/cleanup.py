"""Watchdog dan cleanup retensi (Bagian 9.2, kebijakan retensi produk).

Dijalankan berkala oleh scheduler eksternal/RQ cron:
  python -m app.jobs.cleanup   (watchdog + cleanup sekali jalan)
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.db import SessionLocal
from app.models import (
    EmailToken,
    Meeting,
    SessionRow,
    Summary,
    TranscriptChunk,
    TranscriptSegment,
    User,
)
from app.observability import get_logger
from app.services import quota, storage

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
            ):
                storage.delete_object(meeting.audio_key)
                meeting.audio_key = None
                audio_deleted += 1
            if (
                user.transcript_retention_days is not None
                and now - created >= timedelta(days=user.transcript_retention_days)
            ):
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


if __name__ == "__main__":
    watchdog()
    cleanup_retention()
