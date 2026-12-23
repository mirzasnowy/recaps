"""Ekspor data, hapus semua data, hapus akun bersih, log tanpa isi pengguna."""

import uuid
from pathlib import Path

from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.models import (
    ApiToken,
    Consent,
    Document,
    Meeting,
    QaLog,
    SessionRow,
    Summary,
    TranscriptChunk,
    TranscriptSegment,
    UsageEvent,
    User,
)
from tests.conftest import upload_meeting


def test_export_and_delete_all_data(user_a):
    c, user = user_a
    meeting_id, _ = upload_meeting(c)
    c.post("/api/v1/documents/note",
           json={"title": "Catatan", "text": "Isi catatan penting untuk ekspor."})
    exported = c.get("/api/v1/me/export")
    assert exported.status_code == 200
    body = exported.json()
    assert body["user"]["email"] == user["email"]
    assert body["meetings"][0]["id"] == meeting_id
    assert body["meetings"][0]["segments"]
    assert body["documents"][0]["chunks"]

    assert c.delete("/api/v1/me/data").status_code == 422
    assert c.request("DELETE", "/api/v1/me/data", json={"password": "kata-sandi-kuat-123"}).status_code == 200
    assert c.get("/api/v1/meetings").json()["items"] == []
    assert c.get("/api/v1/documents").json()["items"] == []
    # Akun masih ada.
    assert c.get("/api/v1/me").status_code == 200


def test_delete_account_removes_everything(user_a):
    c, user = user_a
    user_id = uuid.UUID(user["id"])
    upload_meeting(c)
    # Simpan audio agar ada objek storage yang harus ikut terhapus.
    c.patch("/api/v1/me", json={"audio_retention_days": 30})
    meeting_id, _ = upload_meeting(c, title="Kedua")
    storage_root = Path(get_settings().local_storage_dir)
    audio_files = list(storage_root.rglob("original"))
    assert audio_files

    resp = c.request("DELETE", "/api/v1/me", json={"password": "kata-sandi-kuat-123"})
    assert resp.status_code == 200, resp.text
    assert c.get("/api/v1/me").status_code == 401
    with SessionLocal() as db:
        for model in (User, SessionRow, ApiToken, Meeting, TranscriptSegment,
                      TranscriptChunk, Summary, Document, UsageEvent, QaLog, Consent):
            count = db.execute(
                select(func.count()).select_from(model).where(
                    model.id == user_id if model is User else model.user_id == user_id
                )
            ).scalar_one()
            assert count == 0, model.__tablename__
    assert not list(storage_root.rglob("original"))
    assert meeting_id


def test_logs_do_not_contain_user_content(user_a, capsys):
    c, _user = user_a
    secret_sentence = "KalimatRahasiaUnikXYZ tentang proyek sangat rahasia sekali."
    c.post("/api/v1/documents/note",
           json={"title": "Rahasia", "text": secret_sentence})
    c.post("/api/v1/ask",
           json={"question": "Apa isi KalimatRahasiaUnikXYZ?", "use_kb": True})
    captured = capsys.readouterr()
    assert "KalimatRahasiaUnikXYZ" not in captured.out
    assert "KalimatRahasiaUnikXYZ" not in captured.err
    assert "kata-sandi" not in captured.out
