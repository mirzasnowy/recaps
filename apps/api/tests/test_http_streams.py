import uuid

from app.db import SessionLocal
from app.models import TranscriptSegment, User
from app.services.account_export import export_json
from app.services.state import ConnectionLease
from tests.conftest import upload_meeting


def test_nested_export_spans_batches_and_preserves_owner(user_a, user_b):
    client, owner = user_a
    mid, _ = upload_meeting(client)
    upload_meeting(user_b[0], title="other account")
    uid = uuid.UUID(owner["id"])
    with SessionLocal() as db:
        db.add_all(TranscriptSegment(
            user_id=uid, meeting_id=uuid.UUID(mid), idx=index,
            start_ms=index, end_ms=index+1, text="kata" * 300,
        ) for index in range(100, 500))
        db.commit()
        chunks = list(export_json(db, db.get(User, uid)))
        assert len(chunks) > 5
        assert max(map(len, chunks)) < 70000
    archive = client.get("/api/v1/me/export").json()
    assert len(archive["meetings"]) == 1
    segments = archive["meetings"][0]["segments"]
    assert [s["idx"] for s in segments[-400:]] == list(range(100, 500))
    assert set(archive) == {
        "user", "exported_at", "meetings", "saved_notes", "documents",
        "qa_logs", "usage_events", "consents", "glossary",
    }


def test_event_stream_capacity_is_released_on_completion(user_a):
    client, owner = user_a
    mid, _ = upload_meeting(client)
    url = f"/api/v1/meetings/{mid}/events"
    slots = [ConnectionLease("http", owner["id"], 3, 24, 195) for _ in range(3)]
    for slot in slots:
        assert slot.acquire()
    assert client.get(url).status_code == 429
    slots[0].release()
    for _ in range(4):
        assert "event: done" in client.get(url).text
    for slot in slots:
        slot.release()
