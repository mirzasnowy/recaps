"""Knowledge base: upload dokumen, catatan manual, daftar, hapus."""

import contextlib
import hashlib
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import (
    decode_cursor,
    document_out,
    get_current_user,
    get_owned_document,
    paginate,
)
from app.errors import ApiError, quota_exceeded
from app.models import Document, User
from app.plans import plan_for
from app.schemas import NoteIn, UploadUrlIn
from app.services import storage, uploads
from app.services.queue import enqueue

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

DOC_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
}
DOC_EXTENSIONS = (".pdf", ".docx", ".txt", ".md", ".markdown")


def _check_kb_quota(db: Session, user: User, additional_bytes: int) -> None:
    plan = plan_for(user.plan)
    count, total_bytes = db.execute(
        select(func.count(Document.id), func.coalesce(func.sum(Document.bytes), 0)).where(
            Document.user_id == user.id
        )
    ).one()
    if count >= plan["max_docs"]:
        raise quota_exceeded("Kuota jumlah dokumen knowledge base habis.")
    if int(total_bytes) + additional_bytes > plan["max_kb_bytes"]:
        raise quota_exceeded("Kuota ukuran knowledge base habis.")


@router.post("/upload-url")
def document_upload_url(
    payload: UploadUrlIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.content_type not in DOC_CONTENT_TYPES or not payload.filename.lower().endswith(
        DOC_EXTENSIONS
    ):
        raise ApiError(400, "unsupported_format", "Format dokumen tidak didukung.")
    if payload.size_bytes > get_settings().max_document_bytes:
        raise ApiError(413, "file_too_large", "Dokumen terlalu besar.")
    uploads.check_admission(user, request, "document-sign")
    with uploads.write_lock(db):
        if not payload.allow_duplicate:
            uploads.warn_if_duplicate(db, user.id, Document, payload.content_fingerprint)
        _check_kb_quota(db, user, payload.size_bytes)
        doc_id = uuid.uuid4()
        key = f"u/{user.id}/d/{doc_id}/original"
        uploads.reserve(db, user.id, doc_id, "document", key, payload.size_bytes)
        result = uploads.signed_upload(key, payload.content_type, payload.size_bytes)
        db.add(Document(
            id=doc_id,
            user_id=user.id,
            filename=payload.filename,
            status="queued",
            bytes=payload.size_bytes,
            content_fingerprint=payload.content_fingerprint,
            file_key=key,
        ))
        db.commit()
        return {"id": str(doc_id), **result}


@router.post("/note", status_code=201)
def create_note(
    payload: NoteIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = payload.text.encode("utf-8")
    chunk_digest = hashlib.sha256(data).digest()
    fingerprint = hashlib.sha256(chunk_digest).hexdigest()
    uploads.check_admission(user, request, "document-note")
    with uploads.write_lock(db):
        if not payload.allow_duplicate:
            uploads.warn_if_duplicate(db, user.id, Document, fingerprint)
        _check_kb_quota(db, user, len(data))
        filename = payload.title if payload.title.lower().endswith(".md") else f"{payload.title}.md"
        document = Document(
            user_id=user.id, filename=filename, status="queued", bytes=len(data),
            content_fingerprint=fingerprint,
        )
        db.add(document)
        db.commit()
        db.refresh(document)
    key = f"u/{user.id}/d/{document.id}/original"
    storage.put_bytes(key, data, "text/markdown")
    document.file_key = key
    db.commit()
    enqueue("app.jobs.index_document.index_document", str(document.id))
    db.refresh(document)
    return document_out(document)


@router.post("/{document_id}/complete-upload", status_code=202)
def document_complete_upload(
    document_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uploads.check_admission(user, request, "document-complete")
    with uploads.confirm_lock(db):
        document = get_owned_document(db, user.id, document_id)
        if document.status == "indexed":
            return {"id": str(document.id), "status": document.status}
        reservation = uploads.get(db, document.file_key, user.id, document.id, "document")
        db.refresh(document, with_for_update=True)
        if reservation.confirmed:
            return {"id": str(document.id), "status": document.status}
        if document.status != "queued":
            raise ApiError(409, "invalid_state", "Dokumen tidak menunggu upload.")
        actual = storage.head_size(reservation.key)
        if actual is None:
            raise ApiError(400, "upload_missing", "File belum terunggah.")
        if actual != reservation.size_bytes or actual > get_settings().max_document_bytes:
            document.file_key = None
            document.status = "failed"
            document.error_code = "unsupported_format"
            db.commit()
            raise ApiError(413, "file_too_large", "Ukuran dokumen tidak sesuai.")
        reservation.confirmed = True
        db.commit()
    enqueue("app.jobs.index_document.index_document", str(document.id))
    db.refresh(document)
    return {"id": str(document.id), "status": document.status}


@router.get("")
def list_documents(
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Document).where(Document.user_id == user.id)
    decoded = decode_cursor(cursor)
    if decoded:
        created_at, row_id = decoded
        with contextlib.suppress(ValueError):
            query = query.where(
                tuple_(Document.created_at, Document.id) < (created_at, uuid.UUID(row_id))
            )
    rows = db.execute(
        query.order_by(Document.created_at.desc(), Document.id.desc()).limit(limit + 1)
    ).scalars().all()
    page, next_cursor = paginate(rows, limit)
    return {"items": [document_out(d) for d in page], "next_cursor": next_cursor}


@router.get("/{document_id}")
def get_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return document_out(get_owned_document(db, user.id, document_id))


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = get_owned_document(db, user.id, document_id)
    storage.require_deletion(document.file_key)
    db.delete(document)
    db.commit()
    return {"ok": True}
