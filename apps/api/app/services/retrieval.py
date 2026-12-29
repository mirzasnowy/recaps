"""Retrieval cosine: pgvector di Postgres, Python cosine di SQLite (9.6)."""

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import DocChunk, Document, TranscriptChunk, TranscriptSegment
from app.services.chunking import build_chunks
from app.services.embed import cosine

LIVE_HISTORY_SEGMENTS = 2000
LIVE_HISTORY_EMBED_LIMIT = 16
_WORD = re.compile(r"[^\W_]{3,}")


@dataclass
class Retrieved:
    kind: str  # 'transcript' | 'document'
    text: str
    score: float
    start_ms: int | None = None
    end_ms: int | None = None
    document_id: uuid.UUID | None = None
    filename: str | None = None
    page: int | None = None
    speaker: str | None = None


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def _vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in vec) + "]"


def search_transcript(
    db: Session,
    user_id: uuid.UUID,
    meeting_id: uuid.UUID,
    query_vec: list[float],
    limit: int = 6,
) -> list[Retrieved]:
    if _is_postgres(db):
        rows = db.execute(
            text(
                "SELECT start_ms, end_ms, text, "
                "1 - (embedding <=> CAST(:q AS vector)) AS score "
                "FROM transcript_chunks "
                "WHERE user_id = :uid AND meeting_id = :mid "
                "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :lim"
            ),
            {"q": _vector_literal(query_vec), "uid": str(user_id),
             "mid": str(meeting_id), "lim": limit},
        ).all()
        return [
            Retrieved("transcript", r.text, float(r.score), r.start_ms, r.end_ms)
            for r in rows
        ]
    chunks = db.execute(
        select(TranscriptChunk).where(
            TranscriptChunk.user_id == user_id,
            TranscriptChunk.meeting_id == meeting_id,
        )
    ).scalars().all()
    scored = [
        Retrieved("transcript", c.text, cosine(query_vec, list(c.embedding or [])),
                  c.start_ms, c.end_ms)
        for c in chunks
    ]
    return sorted(scored, key=lambda r: r.score, reverse=True)[:limit]


def search_documents(
    db: Session, user_id: uuid.UUID, query_vec: list[float], limit: int = 4
) -> list[Retrieved]:
    if _is_postgres(db):
        rows = db.execute(
            text(
                "SELECT dc.document_id, dc.page, dc.text, d.filename, "
                "1 - (dc.embedding <=> CAST(:q AS vector)) AS score "
                "FROM doc_chunks dc JOIN documents d ON d.id = dc.document_id "
                "WHERE dc.user_id = :uid AND d.user_id = :uid AND d.status = 'indexed' "
                "ORDER BY dc.embedding <=> CAST(:q AS vector) LIMIT :lim"
            ),
            {"q": _vector_literal(query_vec), "uid": str(user_id), "lim": limit},
        ).all()
        return [
            Retrieved("document", r.text, float(r.score), document_id=r.document_id,
                      filename=r.filename, page=r.page)
            for r in rows
        ]
    rows = db.execute(
        select(DocChunk, Document.filename)
        .join(Document, Document.id == DocChunk.document_id)
        .where(
            DocChunk.user_id == user_id,
            Document.user_id == user_id,
            Document.status == "indexed",
        )
    ).all()
    scored = [
        Retrieved(
            "document", chunk.text, cosine(query_vec, list(chunk.embedding or [])),
            document_id=chunk.document_id, filename=filename, page=chunk.page,
        )
        for chunk, filename in rows
    ]
    return sorted(scored, key=lambda r: r.score, reverse=True)[:limit]


def search_live_history(
    db: Session,
    user_id: uuid.UUID,
    meeting_id: uuid.UUID,
    before_idx: int,
    question: str,
    query_vec: list[float],
    embedder,
) -> list[Retrieved]:
    """Rangking bagian yang lebih tua dari jendela live tanpa menunggu finalisasi."""
    segments = db.execute(
        select(TranscriptSegment.start_ms, TranscriptSegment.end_ms, TranscriptSegment.text)
        .where(
            TranscriptSegment.user_id == user_id,
            TranscriptSegment.meeting_id == meeting_id,
            TranscriptSegment.idx < before_idx,
        )
        .order_by(TranscriptSegment.idx.desc())
        .limit(LIVE_HISTORY_SEGMENTS)
    ).all()
    chunks = build_chunks(list(reversed(segments)))
    if len(chunks) > LIVE_HISTORY_EMBED_LIMIT:
        terms = set(_WORD.findall(question.casefold()))
        chunks = sorted(
            reversed(chunks),
            key=lambda chunk: len(terms.intersection(_WORD.findall(chunk.text.casefold()))),
            reverse=True,
        )[:LIVE_HISTORY_EMBED_LIMIT]
    vectors = embedder.embed_passages([chunk.text for chunk in chunks]) if chunks else []
    scored = [
        Retrieved("transcript", chunk.text, cosine(query_vec, vector),
                  chunk.start_ms, chunk.end_ms)
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    return sorted(scored, key=lambda item: item.score, reverse=True)[:3]
