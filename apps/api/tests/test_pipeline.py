"""Pipeline upload -> proses -> transkrip/chunk/ringkasan, idempotensi, format."""

import uuid

from sqlalchemy import func, select

from app.db import SessionLocal
from app.jobs import process_meeting as meeting_jobs
from app.jobs.process_meeting import process_meeting
from app.models import Meeting, Summary, TranscriptChunk, TranscriptSegment, UsageEvent
from app.services.asr.base import AsrSegment
from tests.conftest import make_wav_bytes, upload_meeting


def test_upload_to_transcript_summary_action_items(user_a):
    c, _user = user_a
    meeting_id, result = upload_meeting(c)
    assert result["status"] == "done", result

    detail = c.get(f"/api/v1/meetings/{meeting_id}").json()
    assert detail["status"] == "done"
    assert detail["duration_sec"] == 2
    # Retensi audio default 0 hari: audio dihapus setelah transkrip jadi.
    assert detail["has_audio"] is False

    transcript = c.get(f"/api/v1/meetings/{meeting_id}/transcript").json()
    assert len(transcript["segments"]) == 4
    assert "deadline" in transcript["segments"][1]["text"]

    summary = c.get(f"/api/v1/meetings/{meeting_id}/summary").json()
    assert summary["model"] == "extractive-fallback"
    assert summary["summary_md"]
    assert len(summary["action_items"]) >= 1
    assert any("Budi" in item["task"] for item in summary["action_items"])

    with SessionLocal() as db:
        chunks = db.execute(select(TranscriptChunk)).scalars().all()
        assert len(chunks) >= 1
        assert len(chunks[0].embedding) == 384
        usage = db.execute(
            select(UsageEvent).where(UsageEvent.kind == "asr_seconds")
        ).scalars().all()
        assert sum(float(u.amount) for u in usage) == 2.0

    events = c.get(f"/api/v1/meetings/{meeting_id}/events")
    assert events.status_code == 200
    assert "event: done" in events.text


def test_transcript_segments_expose_asr_languages(user_a, monkeypatch):
    c, _user = user_a
    monkeypatch.setattr(meeting_jobs, "transcribe_upload", lambda *_: [
        AsrSegment(0, 800, "Ringkasan rapat.", language="id"),
        AsrSegment(800, 1600, "The proposal is ready.", language="en"),
    ])
    meeting_id, result = upload_meeting(c)
    assert result["status"] == "done"
    transcript = c.get(f"/api/v1/meetings/{meeting_id}/transcript").json()
    assert [(s["language"], s["start_ms"]) for s in transcript["segments"]] == [
        ("id", 0), ("en", 800),
    ]


def test_job_idempotent_second_run(user_a):
    c, _user = user_a
    meeting_id, _ = upload_meeting(c)
    process_meeting(meeting_id)
    process_meeting(meeting_id)
    with SessionLocal() as db:
        segments = db.execute(
            select(func.count(TranscriptSegment.id))
        ).scalar_one()
        chunks = db.execute(select(func.count(TranscriptChunk.id))).scalar_one()
        summaries = db.execute(select(func.count(Summary.meeting_id))).scalar_one()
        asr_total = db.execute(
            select(func.coalesce(func.sum(UsageEvent.amount), 0)).where(
                UsageEvent.kind == "asr_seconds"
            )
        ).scalar_one()
    assert segments == 4
    assert chunks >= 1
    assert summaries == 1
    assert float(asr_total) == 2.0


def test_unsupported_format_rejected(user_a):
    c, _user = user_a
    meeting_id = c.post(
        "/api/v1/meetings", json={"title": "x", "source": "upload"}
    ).json()["id"]
    resp = c.post(
        f"/api/v1/meetings/{meeting_id}/upload-url",
        json={"filename": "jahat.exe", "content_type": "application/x-msdownload",
              "size_bytes": 100},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "unsupported_format"


def test_fake_audio_content_fails_processing(user_a):
    c, _user = user_a
    meeting_id, result = upload_meeting(c, wav=b"bukan audio sama sekali" * 10)
    assert result["status"] == "failed"
    detail = c.get(f"/api/v1/meetings/{meeting_id}").json()
    assert detail["error_code"] == "unsupported_format"


def test_upload_size_mismatch_rejected(user_a):
    c, _user = user_a
    wav = make_wav_bytes()
    meeting_id = c.post(
        "/api/v1/meetings", json={"title": "x", "source": "upload"}
    ).json()["id"]
    resp = c.post(
        f"/api/v1/meetings/{meeting_id}/upload-url",
        json={"filename": "a.wav", "content_type": "audio/wav",
              "size_bytes": len(wav) + 100},
    )
    url = resp.json()["url"]
    assert c.put(url, content=wav, headers={"Content-Type": "audio/wav"}).status_code == 200
    resp = c.post(f"/api/v1/meetings/{meeting_id}/complete-upload", json={})
    assert resp.status_code == 413


def test_segment_edit_rebuilds_index(user_a):
    c, _user = user_a
    meeting_id, _ = upload_meeting(c)
    resp = c.patch(
        f"/api/v1/meetings/{meeting_id}/segments/1",
        json={"text": "Klien mengubah deadline menjadi tanggal 20 Januari."},
    )
    assert resp.status_code == 200
    assert resp.json()["edited"] is True
    with SessionLocal() as db:
        chunk_text = " ".join(
            chunk.text for chunk in db.execute(select(TranscriptChunk)).scalars()
        )
    assert "20 Januari" in chunk_text
    meeting = c.get(f"/api/v1/meetings/{meeting_id}").json()
    assert meeting["status"] == "done"
    with SessionLocal() as db:
        assert db.get(Meeting, uuid.UUID(meeting["id"])) is not None
