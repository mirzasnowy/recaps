"""Retrieval cosine: pgvector di Postgres, Python cosine di SQLite (9.6)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import DocChunk, Document, TranscriptChunk
from app.services.embed import cosine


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
                "WHERE dc.user_id = :uid "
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
        .where(DocChunk.user_id == user_id)
    ).all()
    scored = [
        Retrieved(
            "document", chunk.text, cosine(query_vec, list(chunk.embedding or [])),
            document_id=chunk.document_id, filename=filename, page=chunk.page,
        )
        for chunk, filename in rows
    ]
    return sorted(scored, key=lambda r: r.score, reverse=True)[:limit]
