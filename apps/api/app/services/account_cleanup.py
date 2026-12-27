from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    ApiToken,
    CloudNote,
    Consent,
    Document,
    GlossaryTerm,
    Meeting,
    QaLog,
    UsageEvent,
    User,
)
from app.services import storage


def _collect_storage_keys(db: Session, user_id) -> list[str]:
    keys = [
        m.audio_key
        for m in db.execute(select(Meeting).where(Meeting.user_id == user_id)).scalars()
        if m.audio_key
    ]
    keys += [
        d.file_key
        for d in db.execute(select(Document).where(Document.user_id == user_id)).scalars()
        if d.file_key
    ]
    keys += [k for k in db.scalars(select(CloudNote.audio_key).where(
        CloudNote.user_id == user_id)) if k]
    return keys


def delete_user_data(db: Session, user: User) -> None:
    # Objek storage dulu, baru baris database (Bagian 6).
    for key in _collect_storage_keys(db, user.id):
        storage.require_deletion(key)
    for model in (GlossaryTerm, CloudNote, QaLog, Consent, UsageEvent, Document, Meeting, ApiToken):
        db.execute(delete(model).where(model.user_id == user.id))
