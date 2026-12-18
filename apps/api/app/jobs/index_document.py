"""Job index_document: PDF per halaman, DOCX, TXT/MD (Bagian 9.5)."""

import io
import uuid

from sqlalchemy import delete

from app.db import SessionLocal
from app.models import DocChunk, Document
from app.observability import get_logger
from app.services import prices, quota, storage
from app.services.chunking import build_doc_chunks
from app.services.embed import get_embedder
from app.services.summary import estimate_tokens

log = get_logger("recaps.job.index_document")


class NoTextLayer(Exception):
    pass


class UnsupportedDocument(Exception):
    pass


def extract_paragraphs(filename: str, data: bytes) -> list[tuple[str, int | None]]:
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        paragraphs: list[tuple[str, int | None]] = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for para in text.split("\n\n"):
                if para.strip():
                    paragraphs.append((para.strip(), page_number))
        if not paragraphs:
            raise NoTextLayer()
        return paragraphs
    if name.endswith(".docx"):
        import docx

        document = docx.Document(io.BytesIO(data))
        paragraphs = [(p.text.strip(), None) for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    paragraphs.append((" | ".join(cells), None))
        if not paragraphs:
            raise NoTextLayer()
        return paragraphs
    if name.endswith((".txt", ".md", ".markdown")):
        text = data.decode("utf-8", errors="replace")
        paragraphs = [(p.strip(), None) for p in text.split("\n\n") if p.strip()]
        if not paragraphs:
            raise NoTextLayer()
        return paragraphs
    raise UnsupportedDocument()


def index_document(document_id: str) -> None:
    try:
        doc_id = uuid.UUID(document_id)
    except (ValueError, AttributeError):
        return
    with SessionLocal() as db:
        document = db.get(Document, doc_id)
        if document is None or not document.file_key:
            return
        filename, file_key, user_id = document.filename, document.file_key, document.user_id
    try:
        data = storage.read_bytes(file_key)
        paragraphs = extract_paragraphs(filename, data)
        chunks = build_doc_chunks(paragraphs)
        if not chunks:
            raise NoTextLayer()
        vectors = get_embedder().embed_passages([c.text for c in chunks])
        with SessionLocal() as db, db.begin():
            document = db.get(Document, doc_id)
            if document is None:
                return
            db.execute(delete(DocChunk).where(DocChunk.document_id == doc_id))
            for i, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
                db.add(
                    DocChunk(
                        document_id=doc_id,
                        user_id=user_id,
                        chunk_index=i,
                        page=chunk.page,
                        text=chunk.text,
                        embedding=[float(v) for v in vector],
                    )
                )
            tokens = sum(estimate_tokens(c.text) for c in chunks)
            quota.record_usage(
                db, user_id, "embed_tokens", tokens, prices.embed_cost_usd(tokens)
            )
            document.status = "indexed"
            document.error_code = None
    except NoTextLayer:
        _mark_failed(doc_id, "no_text_layer")
    except UnsupportedDocument:
        _mark_failed(doc_id, "unsupported_format")
    except Exception:
        log.exception("index_document_failed", document_id=str(doc_id))
        _mark_failed(doc_id, "internal_error")
        raise


def _mark_failed(doc_id: uuid.UUID, error_code: str) -> None:
    with SessionLocal() as db:
        document = db.get(Document, doc_id)
        if document is not None:
            document.status = "failed"
            document.error_code = error_code
            db.commit()
