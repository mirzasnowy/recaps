import uuid
from types import SimpleNamespace

from app.db import SessionLocal
from app.jobs.common import replace_segments_and_chunks
from app.models import Meeting, Summary, User
from app.services.asr import diarization, engines
from app.services.asr.base import AsrSegment
from app.services.asr.diarization import Turn
from app.services.llm.extractive import extract_action_items
from app.services.qa import build_context
from app.services.summary import _segment_lines
from tests.conftest import upload_meeting


def test_turns_split_words_preserve_text_and_abstain(monkeypatch):
    turns = [
        Turn(0, 1000, 17),
        Turn(1000, 2000, 2),
        Turn(2000, 3000, 9),
        Turn(3000, 4000, 17),
        Turn(4000, 5000, 17),
        Turn(4000, 5000, 9),
    ]
    monkeypatch.setattr(engines, "_read_samples", lambda _: [])
    monkeypatch.setattr(diarization, "detect", lambda *_: turns)
    words = [
        SimpleNamespace(start=i, end=i + 1, word=w)
        for i, w in enumerate(["Satu.", " Two.", " Tiga.", " Lagi.", " Serentak.", " Jauh."])
    ]
    text = "".join(w.word for w in words)
    decoded = [SimpleNamespace(start=0, end=6, words=words, text=text)]
    result = diarization.split_by_speaker("sample", decoded, "models")
    assert [s.speaker for s in result] == ["Speaker 1", "Speaker 2", "Speaker 3", "Speaker 1", None]
    assert [s.start_ms for s in result] == [0, 1000, 2000, 3000, 4000]
    assert " ".join(s.text for s in result) == text
    assert _segment_lines(result)[1] == "[00:01] Speaker 2: Two."

    def unavailable(*args):
        raise RuntimeError

    monkeypatch.setattr(diarization, "detect", unavailable)
    assert diarization.split_by_speaker("sample", decoded, "missing") == [AsrSegment(0, 6000, text)]


def test_explicit_owner_wins_over_speaker_and_decisions_are_not_assignments():
    items = extract_action_items(
        "Speaker 1: Rina, tolong uji login Jumat.\n"
        "Speaker 2: Saya akan kirim hasil uji.\n"
        "Speaker 3: Kita sepakat akan menutup pendaftaran."
    )
    assert [(a["owner"], a["due"]) for a in items] == [("Rina", "Jumat"), ("Speaker 2", None)]


def test_rename_scoped_to_meeting_updates_tasks_and_context(user_a, user_b):
    browser, _ = user_a
    other, _ = user_b
    mid = uuid.UUID(upload_meeting(browser)[0])
    path = f"/api/v1/meetings/{mid}/speaker"
    body = {"previous": "Speaker 1", "name": "Dina"}
    with SessionLocal() as db, db.begin():
        meeting = db.get(Meeting, mid)
        replace_segments_and_chunks(
            db,
            meeting,
            [
                AsrSegment(0, 1000, "Saya akan kirim laporan Jumat.", "Speaker 1"),
                AsrSegment(1000, 2000, "Baik.", "Speaker 2"),
                AsrSegment(2000, 3000, "Siap.", "Speaker 1"),
            ],
        )
        db.get(Summary, mid).action_items = [{"owner": "Speaker 1", "task": "Kirim", "done": True}]
    assert other.patch(path, json=body).status_code == 404
    assert browser.patch(path, json={**body, "name": "Speaker 2"}).status_code == 409
    assert browser.patch(path, json={**body, "name": "[T1]"}).status_code == 422
    assert browser.patch(path, json=body).json() == {"updated": 2}
    assert browser.patch(path, json=body).status_code == 404
    with SessionLocal() as db:
        meeting = db.get(Meeting, mid)
        (task,) = db.get(Summary, mid).action_items
        assert task == {"owner": "Dina", "task": "Kirim", "done": True}
        blocks, _ = build_context(
            db,
            db.get(User, meeting.user_id),
            meeting,
            "Siapa kirim laporan?",
            False,
            "post",
            account_provider=True,
        )
        block = next(b for b in blocks if b.citation["start_ms"] == 0)
        assert "Dina: Saya" in block.text
        assert block.source == "Saya akan kirim laporan Jumat."
