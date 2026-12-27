"""Job index_document: PDF per halaman, DOCX, TXT/MD (Bagian 9.5)."""

import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from sqlalchemy import delete

from app.config import get_settings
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


class DocumentLimitExceeded(Exception):
    pass


def extract_paragraphs(filename: str, data: bytes) -> list[tuple[str, int | None]]:
    with tempfile.TemporaryDirectory(prefix="recaps-doc-") as workdir:
        source = Path(workdir) / "source"
        output = Path(workdir) / "result"
        source.write_bytes(data)
        try:
            result = subprocess.run(
                [sys.executable, "-m", "app.jobs.document_parser", str(source), str(output),
                 "input" + Path(filename).suffix.lower()],
                timeout=18,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as exc:
            raise DocumentLimitExceeded() from exc
        if result.returncode == 2 or result.returncode < 0:
            raise DocumentLimitExceeded()
        if result.returncode:
            raise UnsupportedDocument()
        with output.open(encoding="utf-8") as stream:
            encoded = stream.read(4 * 1024 * 1024 + 1)
        if len(encoded) > 4 * 1024 * 1024:
            raise DocumentLimitExceeded()
        paragraphs = [tuple(item) for item in json.loads(encoded)]
        if not paragraphs:
            raise NoTextLayer()
        return paragraphs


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
        try:
            data = storage.read_bytes(file_key, limit=get_settings().max_document_bytes)
        except ValueError as exc:
            raise DocumentLimitExceeded() from exc
        paragraphs = extract_paragraphs(filename, data)
        chunks = build_doc_chunks(paragraphs)
        if len(chunks) > 500:
            raise DocumentLimitExceeded()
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
    except DocumentLimitExceeded:
        _mark_failed(doc_id, "document_limits")
    except NoTextLayer:
        _mark_failed(doc_id, "no_text_layer")
    except UnsupportedDocument:
        _mark_failed(doc_id, "unsupported_format")
    except Exception as error:
        log.error("index_document_failed", error_type=type(error).__name__)
        _mark_failed(doc_id, "internal_error")
        raise


def _mark_failed(doc_id: uuid.UUID, error_code: str) -> None:
    with SessionLocal() as db:
        document = db.get(Document, doc_id)
        if document is not None:
            document.status = "failed"
            document.error_code = error_code
            db.commit()
