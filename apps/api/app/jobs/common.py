"""Helper bersama job: ganti segmen/chunk/summary secara idempotent."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Meeting, Summary, TranscriptChunk, TranscriptSegment
from app.services import prices, quota
from app.services.chunking import build_chunks
from app.services.embed import get_embedder
from app.services.summary import SummaryResult, estimate_tokens


def replace_segments_and_chunks(db: Session, meeting: Meeting, segments) -> None:
    """Hapus lama lalu sisipkan baru dalam transaksi pemanggil."""
    db.execute(
        delete(TranscriptSegment).where(TranscriptSegment.meeting_id == meeting.id)
    )
    db.execute(
        delete(TranscriptChunk).where(TranscriptChunk.meeting_id == meeting.id)
    )
    for i, seg in enumerate(segments):
        db.add(
            TranscriptSegment(
                meeting_id=meeting.id,
                user_id=meeting.user_id,
                idx=i,
                start_ms=int(seg.start_ms),
                end_ms=int(seg.end_ms),
                speaker=getattr(seg, "speaker", None),
                language=getattr(seg, "language", None),
                text=seg.text,
                edited=False,
            )
        )
    chunks = build_chunks(list(segments))
    vectors = get_embedder().embed_passages([c.text for c in chunks]) if chunks else []
    for chunk, vector in zip(chunks, vectors, strict=True):
        db.add(
            TranscriptChunk(
                meeting_id=meeting.id,
                user_id=meeting.user_id,
                start_ms=chunk.start_ms,
                end_ms=chunk.end_ms,
                text=chunk.text,
                embedding=[float(v) for v in vector],
            )
        )
    if chunks:
        tokens = sum(estimate_tokens(c.text) for c in chunks)
        quota.record_usage(
            db, meeting.user_id, "embed_tokens", tokens,
            prices.embed_cost_usd(tokens), meeting.id,
        )


def rebuild_chunks_from_segments(db: Session, meeting: Meeting) -> None:
    segments = db.execute(
        select(TranscriptSegment)
        .where(TranscriptSegment.meeting_id == meeting.id)
        .order_by(TranscriptSegment.idx)
    ).scalars().all()
    db.execute(
        delete(TranscriptChunk).where(TranscriptChunk.meeting_id == meeting.id)
    )
    chunks = build_chunks(segments)
    vectors = get_embedder().embed_passages([c.text for c in chunks]) if chunks else []
    for chunk, vector in zip(chunks, vectors, strict=True):
        db.add(
            TranscriptChunk(
                meeting_id=meeting.id,
                user_id=meeting.user_id,
                start_ms=chunk.start_ms,
                end_ms=chunk.end_ms,
                text=chunk.text,
                embedding=[float(v) for v in vector],
            )
        )


def save_summary(db: Session, meeting: Meeting, result: SummaryResult) -> None:
    existing = db.get(Summary, meeting.id)
    action_items = [item.model_dump() for item in result.action_items]
    if existing is None:
        db.add(
            Summary(
                meeting_id=meeting.id,
                user_id=meeting.user_id,
                summary_md=result.summary_md,
                action_items=action_items,
                model=result.model,
                prompt_version=result.prompt_version,
            )
        )
    else:
        existing.summary_md = result.summary_md
        existing.action_items = action_items
        existing.model = result.model
        existing.prompt_version = result.prompt_version
    if result.input_tokens or result.output_tokens:
        quota.record_usage(
            db, meeting.user_id, "llm_in_tokens", result.input_tokens,
            prices.llm_cost_usd(result.model, result.input_tokens, 0), meeting.id,
        )
        quota.record_usage(
            db, meeting.user_id, "llm_out_tokens", result.output_tokens,
            prices.llm_cost_usd(result.model, 0, result.output_tokens), meeting.id,
        )


def get_meeting_or_none(db: Session, meeting_id: str) -> Meeting | None:
    try:
        return db.get(Meeting, uuid.UUID(meeting_id))
    except (ValueError, AttributeError):
        return None
