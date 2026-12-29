"""Stream the existing account archive, including nested rows, in bounded batches."""

import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import document_out, iso, meeting_out, user_out
from app.models import (
    CloudNote,
    Consent,
    DocChunk,
    Document,
    GlossaryTerm,
    Meeting,
    QaLog,
    Summary,
    TranscriptChange,
    TranscriptSegment,
    UsageEvent,
    User,
)


def _array(items):
    yield "["
    for index, item in enumerate(items):
        if index:
            yield ","
        if isinstance(item, dict):
            yield json.dumps(item)
        else:
            yield from item
    yield "]"


def _archive(db: Session, user: User):
    def rows(model, *conditions, order=None):
        query = select(model).where(model.user_id == user.id, *conditions)
        if order is not None:
            query = query.order_by(order)
        return db.scalars(query.execution_options(yield_per=32))

    def meeting_item(meeting):
        summary = db.get(Summary, meeting.id)
        fields = meeting_out(meeting)
        fields["summary"] = {
            "summary_md": summary.summary_md, "action_items": summary.action_items,
            "model": summary.model,
        } if summary else None
        yield json.dumps(fields)[:-1] + ',"segments":'
        segments = rows(
            TranscriptSegment, TranscriptSegment.meeting_id == meeting.id,
            order=TranscriptSegment.idx,
        )
        yield from _array({
            "idx": s.idx, "start_ms": s.start_ms, "end_ms": s.end_ms,
            "speaker": s.speaker, "language": s.language, "text": s.text, "edited": s.edited,
            "segment_id": s.id,
        } for s in segments)
        yield ',"transcript_changes":'
        yield from _array({
            "id": c.id, "segment_id": c.segment_id, "before": c.before,
            "proposed": c.proposed, "confirmed": c.confirmed, "state": c.state,
            "source": c.source, "reason": c.reason, "confidence": c.confidence,
            "decided_at": iso(c.decided_at) if c.decided_at else None,
            "previous_summary": c.previous_summary,
        } for c in rows(TranscriptChange, TranscriptChange.meeting_id == meeting.id,
                        order=TranscriptChange.id))
        yield "}"

    def document_item(document):
        yield json.dumps(document_out(document))[:-1] + ',"chunks":'
        chunks = rows(DocChunk, DocChunk.document_id == document.id, order=DocChunk.chunk_index)
        yield from _array({
            "chunk_index": c.chunk_index, "page": c.page, "text": c.text,
        } for c in chunks)
        yield "}"

    yield json.dumps({"exported_at": iso(datetime.now(UTC)), "user": user_out(user)})[:-1]
    yield ',"meetings":'
    yield from _array(meeting_item(m) for m in rows(Meeting, order=Meeting.created_at))
    yield ',"glossary":'
    yield from _array({"heard": t.heard, "preferred": t.preferred, "kind": t.kind}
                      for t in rows(GlossaryTerm))
    yield ',"saved_notes":'
    yield from _array({
        "id": str(n.id), "title": n.title, **n.content, "audio_bytes": n.audio_bytes,
    } for n in rows(CloudNote))
    yield ',"documents":'
    yield from _array(document_item(d) for d in rows(Document, order=Document.created_at))
    yield ',"qa_logs":'
    yield from _array({
        "id": q.id, "meeting_id": str(q.meeting_id) if q.meeting_id else None,
        "question": q.question, "answer": q.answer, "citations": q.citations,
        "feedback": q.feedback, "created_at": iso(q.created_at),
    } for q in rows(QaLog, order=QaLog.created_at))
    yield ',"usage_events":'
    yield from _array({
        "kind": u.kind, "amount": float(u.amount), "cost_usd": float(u.cost_usd),
        "created_at": iso(u.created_at),
    } for u in rows(UsageEvent, order=UsageEvent.id))
    yield ',"consents":'
    yield from _array({
        "kind": c.kind, "version": c.version, "accepted_at": iso(c.accepted_at),
    } for c in rows(Consent, order=Consent.id))
    yield "}"


def export_json(db: Session, user: User):
    buffer = bytearray()
    for fragment in _archive(db, user):
        buffer.extend(fragment.encode())
        if len(buffer) >= 65536:
            yield bytes(buffer)
            buffer.clear()
    if buffer:
        yield bytes(buffer)
