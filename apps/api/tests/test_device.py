"""Cross-account boundaries, sync conflicts, storage caps and recurring credits."""
import json
import uuid
from datetime import UTC, datetime, timedelta

from app.config import get_settings
from app.db import SessionLocal
from app.models import PlanMeter, User
from app.services import quota

ORIGIN = {"Origin": "http://localhost:3000"}


def save(account, note, revision=0, audio=False, title="Catatan"):
    client, user = account
    return client.put(
        "/api/v1/device/notes/" + note,
        headers=ORIGIN,
        files={
            "data": (None, json.dumps({
                "title": title, "owner": user["id"], "revision": revision,
                "created_at": datetime.now(UTC).isoformat(),
                "segments": [{"start_ms": 0, "end_ms": 1, "text": "Hasil rapat"}],
            })),
            **({"audio": ("test.webm", b"recording", "audio/webm")} if audio else {}),
        },
    )


def test_sync_is_opt_in_and_scoped(user_a, user_b, client):
    a, _ = user_a
    b, _ = user_b
    base = "/api/v1/device/notes"
    note = str(uuid.uuid4())
    url = base + "/" + note
    assert client.get(base).status_code == 401
    assert a.get(base).json()["items"] == []
    assert save(user_a, note, audio=True).status_code == 403
    assert save(user_a, note).json()["revision"] == 1
    assert b.get(url).status_code == 404
    assert b.delete(url + "?revision=1").status_code == 404
    assert save(user_a, note, 1, title="Baru").status_code == 200
    assert save(user_a, note, 1).status_code == 409
    assert a.get(url).json()["title"] == "Baru"
    assert a.delete(url + "?revision=1").status_code == 409
    assert a.delete(url + "?revision=2").status_code == 204
    assert a.get(url).status_code == 404


def test_audio_remains_exportable_after_downgrade(user_a, user_b):
    a, user = user_a
    note = str(uuid.uuid4())
    url = "/api/v1/device/notes/" + note + "/audio?revision=1"
    with SessionLocal() as db:
        account = db.get(User, uuid.UUID(user["id"]))
        account.plan = "plus"
        db.commit()
        assert save(user_a, note, audio=True).status_code == 200
        account.plan = "free"
        db.commit()
    assert a.get(url).content == b"recording"
    assert user_b[0].get(url).status_code == 404
    assert save(user_a, note, 1, audio=True).status_code == 403


def test_new_free_credits_are_once_and_separate_from_plus(user_a, monkeypatch):
    client, user = user_a
    uid = uuid.UUID(user["id"])
    with SessionLocal() as db:
        account = db.get(User, uid)
        quota.reserve_request(db, account)
        meter = db.get(PlanMeter, uid)
        meter.seconds = 120
        meter.day = (datetime.now(UTC)-timedelta(days=40)).date().isoformat()
        db.commit()
        usage = client.get("/api/v1/usage").json()
        assert usage["introductory"] and usage["minutes_used"] == 2
        assert usage["asks_today"] == 1
        account.plan = "plus"
        db.commit()
        quota.reserve_request(db, account)
        assert client.get("/api/v1/usage").json()["asks_today"] == 1
        account.plan = "free"
        db.commit()
        assert client.get("/api/v1/usage").json()["asks_today"] == 1
    monkeypatch.setattr(get_settings(), "smtp_host", "configured")
    blocked = client.get("/api/v1/usage")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "email_verification_required"
    response = client.post("/api/v1/ask", json={"question":"Kapan rapatnya?"})
    assert response.status_code == 403


def test_text_copy_limit_blocks_new_not_updates(user_a):
    ids = [str(uuid.uuid4()) for _ in range(21)]
    for note in ids[:20]:
        assert save(user_a, note).status_code == 200
    assert save(user_a, ids[-1]).status_code == 409
    assert save(user_a, ids[0], 1).status_code == 200
