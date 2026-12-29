from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.jobs.cleanup import cleanup_uploads
from app.models import UploadReservation
from app.services import storage, uploads

DOCUMENTS = "/api/v1/documents"
CONTENTS = b"Example text used for testing uploads"


def sign_doc(client, size=len(CONTENTS)):
    return client.post(DOCUMENTS + "/upload-url", json={
        "filename": "fixture.txt", "content_type": "text/plain", "size_bytes": size,
    })


def write_doc(client, signed, contents=CONTENTS):
    return client.put(signed["url"], headers=signed["headers"], content=contents)


def expire(key, minutes):
    with SessionLocal() as db, db.begin():
        db.get(UploadReservation, key).expires_at = datetime.now(UTC) - timedelta(minutes=minutes)


def test_expired_document_frees_quota_only_after_cleanup(user_a, monkeypatch):
    client, _ = user_a
    monkeypatch.setattr(get_settings(), "max_upload_reservation_bytes", len(CONTENTS))
    signed = sign_doc(client).json()
    assert write_doc(client, signed).status_code == 200
    assert sign_doc(client).status_code == 429
    expire(signed["key"], 5)
    assert client.post(f"{DOCUMENTS}/{signed['id']}/complete-upload", json={}).status_code == 409
    assert cleanup_uploads() == 0
    expire(signed["key"], 61)
    with monkeypatch.context() as m:
        m.setattr(storage, "delete_object", lambda _key: False)
        assert cleanup_uploads() == 0
    assert storage.head_size(signed["key"]) == len(CONTENTS)
    assert cleanup_uploads() == 1
    assert storage.head_size(signed["key"]) is None
    assert client.get(f"{DOCUMENTS}/{signed['id']}").status_code == 404
    assert sign_doc(client).status_code == 200


def test_confirm_twice_only_queues_once_and_keeps_confirmed_file(user_a, user_b, monkeypatch):
    client, _ = user_a
    other, _ = user_b
    signed = sign_doc(client).json()
    route = f"{DOCUMENTS}/{signed['id']}/complete-upload"
    assert other.post(route, json={}).status_code == 404
    assert write_doc(client, signed).status_code == 200
    assert write_doc(client, signed, b"x" * len(CONTENTS)).status_code == 412
    calls = []
    monkeypatch.setattr("app.routers.kb.enqueue", lambda *args: calls.append(args))
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(lambda _: client.post(route, json={}).status_code, range(2))) == [202, 202]
    assert len(calls) == 1
    expire(signed["key"], 61)
    assert cleanup_uploads() == 1
    assert storage.read_bytes(signed["key"]) == CONTENTS


def test_parallel_signs_respect_user_and_global_caps(user_a, user_b, monkeypatch):
    first, _ = user_a
    second, _ = user_b
    monkeypatch.setattr(get_settings(), "max_active_uploads_per_user", 1)
    monkeypatch.setattr(get_settings(), "max_upload_reservation_bytes", 2 * len(CONTENTS))
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = sorted(pool.map(lambda _: sign_doc(first).status_code, range(4)))
    assert codes == [200, 429, 429, 429]
    with SessionLocal() as db:
        row = db.scalar(select(UploadReservation))
        assert row is not None
    assert sign_doc(second, size=len(CONTENTS) + 1).status_code == 429
    assert sign_doc(second).status_code == 200


def test_private_meeting_never_gets_upload_url(user_a):
    client, _ = user_a
    meeting = client.post("/api/v1/meetings", json={"source": "upload", "mode": "private"}).json()
    result = client.post(f"/api/v1/meetings/{meeting['id']}/upload-url", json={
        "filename": "test.wav", "content_type": "audio/wav", "size_bytes": 1234,
    })
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "private_mode"


def test_signed_object_is_create_only(monkeypatch):
    monkeypatch.setattr(get_settings(), "s3_endpoint", "https://object.example.org")
    calls = []

    class FakeStorage:
        def generate_presigned_url(self, operation, Params, ExpiresIn):
            calls.append((operation, Params, ExpiresIn))
            return "https://object.example.org/fixture"

    monkeypatch.setattr(storage, "_s3", FakeStorage)
    result = uploads.signed_upload("qa/fixture.txt", "text/plain", 7)
    assert result["headers"]["If-None-Match"] == "*"
    assert calls[0][1]["IfNoneMatch"] == "*"
    assert calls[0][1]["ContentLength"] == 7


def test_duplicate_reference_fingerprint_warns_only_its_owner(user_a, user_b):
    uploader, _ = user_a
    another, _ = user_b
    note = "/api/v1/documents/note"
    assert uploader.post(note, json={"title": "Original", "text": "Exact fixture content"}).status_code == 201
    same = {"title": "Renamed", "text": "Exact fixture content"}
    warning = uploader.post(note, json=same)
    assert warning.status_code == 409
    assert warning.json()["error"]["code"] == "duplicate_content"
    assert another.post(note, json=same).status_code == 201
    assert uploader.post(note, json={**same, "allow_duplicate": True}).status_code == 201
