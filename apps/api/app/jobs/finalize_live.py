"""Job finalize_live_meeting: chunk, embedding, ringkasan setelah sesi live."""

from sqlalchemy import select

from app.db import SessionLocal
from app.jobs.common import get_meeting_or_none, rebuild_chunks_from_segments, save_summary
from app.models import Summary, TranscriptSegment
from app.observability import get_logger
from app.services.llm.groq import GroqUnavailable, for_account
from app.services.summary import summarize_segments

log = get_logger("recaps.job.finalize_live")


def finalize_live_meeting(meeting_id: str) -> None:
    with SessionLocal() as db:
        meeting = get_meeting_or_none(db, meeting_id)
        if meeting is None:
            return
        if meeting.status == "done" and db.get(Summary, meeting.id) is not None:
            return
        meeting.status = "processing"
        db.commit()
        mid = meeting.id
    try:
        with SessionLocal() as db:
            segments = db.execute(
                select(TranscriptSegment)
                .where(TranscriptSegment.meeting_id == mid)
                .order_by(TranscriptSegment.idx)
            ).scalars().all()
            groq = for_account(db, meeting.user_id)
        summary = summarize_segments(segments, groq)
        with SessionLocal() as db, db.begin():
            meeting = db.get(type(meeting), mid)
            rebuild_chunks_from_segments(db, meeting)
            save_summary(db, meeting, summary)
            if segments:
                meeting.duration_sec = max(
                    meeting.duration_sec or 0, segments[-1].end_ms // 1000
                )
            meeting.status = "done"
            meeting.error_code = None
    except Exception as error:
        log.error("finalize_live_failed", error_type=type(error).__name__)
        with SessionLocal() as db:
            meeting = get_meeting_or_none(db, meeting_id)
            if meeting is not None:
                meeting.status = "failed"
                meeting.error_code = (
                    "groq_unavailable" if isinstance(error, GroqUnavailable) else "internal_error"
                )
                db.commit()
        raise
