"""Isolated plan, review and transcription history checks."""

import uuid

import jiwer
import pytest

from app.db import SessionLocal
from app.models import TranscriptChange, TranscriptChunk, User
from tests.conftest import upload_meeting


def plan(account, value):
    with SessionLocal() as db:
        db.get(User, uuid.UUID(account["id"])).plan = value
        db.commit()


def test_access_after_downgrade_and_ordinary_edit(user_a, user_b):
    client, account = user_a
    mid, _ = upload_meeting(client)
    path = f"/api/v1/meetings/{mid}"
    assert client.get("/api/v1/glossary").status_code == 403
    assert client.post(path + "/corrections").status_code == 403
    plan(account, "plus")
    assert client.post("/api/v1/glossary", json={
        "heard": "sprint planning", "preferred": "Sprint Planning", "kind": "technical",
    }).status_code == 201
    second, b = user_b
    plan(b, "plus")
    assert not second.get("/api/v1/glossary").json()["items"]
    assert second.get(path + "/corrections").status_code == 404
    assert client.post(path + "/corrections").json()["created"] == 1
    item = client.get(path + "/corrections").json()["items"][0]
    plan(account, "free")
    assert not client.get(path + "/transcript").json()["can_correct"]
    assert client.post(path + "/corrections/review", json={
        "ids": [item["id"]], "version": 0, "decision": "accept"}).status_code == 403
    assert client.patch(path + "/segments/0", json={"text": "Ejaan manual"}).status_code == 200
    plan(account, "plus")
    assert client.post(path + "/corrections/review", json={
        "ids": [item["id"]], "version": 0, "decision": "accept"}).status_code == 409


@pytest.mark.parametrize("decision", ["accept", "reject", "edit"])
def test_review_keeps_source_and_timing(user_a, decision):
    client, account = user_a
    plan(account, "plus")
    mid, _ = upload_meeting(client)
    path = f"/api/v1/meetings/{mid}"
    for old, new, kind in [("Budi", "Budy", "name"), ("5 Desember", "8 Desember", "date")]:
        assert client.post("/api/v1/glossary", json={
            "heard": old, "preferred": new, "kind": kind,
        }).status_code == 201
    before = client.get(path + "/transcript").json()
    assert client.post(path + "/corrections").json()["created"] == 2
    assert client.post(path + "/corrections").json()["created"] == 0
    assert before == client.get(path + "/transcript").json()
    items = client.get(path + "/corrections").json()["items"]
    assert client.post(path + "/corrections/review", json={
        "ids": [x["id"] for x in items], "version": 0, "decision": "accept"}).status_code == 422
    item = next(x for x in items if x["idx"] == 2)
    original = before["segments"][2]["text"]
    manual = original.replace("Budi", "Bodie")
    resp = client.post(path + "/corrections/review", json={
        "ids": [item["id"]], "version": 0, "decision": decision, "text": manual})
    assert resp.status_code == 200, resp.text
    current = client.get(path + "/transcript").json()
    result = current["segments"][2]
    assert result["start_ms"] == before["segments"][2]["start_ms"]
    expected = {"accept": item["proposed"], "reject": original, "edit": manual}[decision]
    assert result["text"] == expected
    assert client.get(path + "/summary").json()["version"] == current["version"]
    archive = client.get("/api/v1/me/export").json()
    assert len(archive["glossary"]) == 2
    assert any(c["before"] == original for c in archive["meetings"][0]["transcript_changes"])
    with SessionLocal() as db:
        change = db.get(TranscriptChange, item["id"])
        assert change.before == original
        if decision != "reject":
            assert change.previous_summary["summary_md"]
            assert current["version"] == 1
        assert expected in db.query(TranscriptChunk).one().text


def test_plus_accepts_two_technical_corrections_together(user_a, user_b):
    client, account = user_a
    other, second = user_b
    plan(account, "plus")
    plan(second, "plus")
    mid, _ = upload_meeting(client)
    path = f"/api/v1/meetings/{mid}"
    before = client.get(path + "/transcript").json()
    terms = {0: ("sprint planning", "Sprint Planning"), 3: ("latency", "Latency")}
    for heard, preferred in terms.values():
        assert client.post("/api/v1/glossary", json={
            "heard": heard, "preferred": preferred, "kind": "technical",
        }).status_code == 201

    assert client.post(path + "/corrections").json()["created"] == 2
    review = client.get(path + "/corrections").json()
    assert review["version"] == before["version"] == 0
    assert {item["idx"] for item in review["items"]} == terms.keys()
    assert all(item["confidence"] >= 90 and item["state"] == "pending" for item in review["items"])
    body = {"ids": [item["id"] for item in review["items"]], "decision": "accept", "version": 0}
    url = path + "/corrections/review"
    assert other.post(url, json=body).status_code == 404
    assert client.post(url, json={**body, "version": 1}).status_code == 409
    assert client.get(path + "/transcript").json() == before
    assert client.post(url, json=body).json()["version"] == 2
    assert client.post(url, json=body).status_code == 409

    current = client.get(path + "/transcript").json()
    history = client.get(path + "/corrections").json()
    summary = client.get(path + "/summary").json()
    assert current["version"] == history["version"] == summary["version"] == 2
    expected = before["segments"].copy()
    for idx, (heard, preferred) in terms.items():
        text = expected[idx]["text"].replace(heard, preferred)
        assert preferred in summary["summary_md"]
        expected[idx] = {**expected[idx], "text": text, "edited": True}
    assert current["segments"] == expected  # Includes both timestamps and untouched segments.
    assert {item["id"] for item in history["items"]} == set(body["ids"])
    for item in history["items"]:
        assert item["state"] == "accepted"
        assert item["before"] == before["segments"][item["idx"]]["text"]
        assert item["confirmed"] == expected[item["idx"]]["text"]
    with SessionLocal() as db:
        chunk = db.query(TranscriptChunk).filter_by(meeting_id=uuid.UUID(mid)).one()
        assert chunk.user_id == uuid.UUID(account["id"])
        assert chunk.text == " ".join(segment["text"] for segment in expected)


def test_retention_expires_only_related_changes_and_answers(user_a):
    from datetime import UTC, datetime, timedelta

    from app.jobs.cleanup import cleanup_retention
    from app.models import Meeting, QaLog, Summary, TranscriptSegment

    client, account = user_a
    mid, _ = upload_meeting(client)
    keep, _ = upload_meeting(client)
    for key in (mid, keep):
        url = f"/api/v1/meetings/{key}"
        assert client.patch(url + "/segments/0", json={"text": "Lina akan mengirim faktur."}).is_success
        assert client.post(url + "/ask", json={"question": "Siapa pengirim faktur?"}).is_success
    with SessionLocal() as db:
        db.get(Meeting, uuid.UUID(mid)).created_at = datetime.now(UTC) - timedelta(days=31)
        db.get(User, uuid.UUID(account["id"])).transcript_retention_days = 30
        db.commit()
    cleanup_retention()
    with SessionLocal() as db:
        for model in (TranscriptChange, TranscriptSegment, Summary, TranscriptChunk, QaLog):
            assert not db.query(model).filter_by(meeting_id=uuid.UUID(mid)).count()
            assert db.query(model).filter_by(meeting_id=uuid.UUID(keep)).count()


def test_correction_scores_and_private_boundary(user_a):
    from types import SimpleNamespace

    from app.routers.corrections import propose

    client, account = user_a
    plan(account, "plus")
    mid = client.post("/api/v1/meetings", json={"source": "upload", "mode": "private"}).json()["id"]
    assert client.post(f"/api/v1/meetings/{mid}/corrections").status_code == 409
    term = SimpleNamespace(heard="post grass", preferred="PostgreSQL", kind="technical")
    gold = "Gunakan PostgreSQL untuk basis data"
    raw = "Gunakan post grass untuk basis data"
    suggestion, confidence = propose(raw, term)
    assert confidence < 90
    assert jiwer.wer(gold, suggestion) == 0 < jiwer.wer(gold, raw)
    assert propose(gold, term) is None
    assert propose("Besok tanggal lima belas.", term) is None
    assert propose("Rapat dipindahkan ke bulan depan.", term) is None
