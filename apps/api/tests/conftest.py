"""Fixture tes: SQLite + storage lokal + FakeASR + LLM ekstraktif."""

import io
import math
import os
import struct
import tempfile
import wave

_TMP = tempfile.mkdtemp(prefix="recaps-test-")
os.environ.update(
    {
        "APP_ENV": "test",
        "DATABASE_URL": f"sqlite:///{_TMP}/test.db",
        "REDIS_URL": "",
        "S3_ENDPOINT": "",
        "LOCAL_STORAGE_DIR": f"{_TMP}/storage",
        "QUEUE_MODE": "inline",
        "ASR_ENGINE": "fake",
        "LLM_API_KEY": "",
        "LLM_PROVIDER": "",
        "EMBED_MODEL_DIR": "",
        "EXPOSE_DEV_TOKENS": "true",
        "PUBLIC_WEB_ORIGIN": "http://localhost:3000",
        "STRIPE_SECRET_KEY": "",
        "STRIPE_WEBHOOK_SECRET": "whsec_test_secret",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal, get_engine  # noqa: E402
from app.main import app as api_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.state import reset_state_for_tests  # noqa: E402
from app.stream import app as stream_app  # noqa: E402

Base.metadata.create_all(get_engine())

_counter = {"n": 0}


@pytest.fixture(autouse=True)
def clean_db():
    reset_state_for_tests()
    yield
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    reset_state_for_tests()


@pytest.fixture
def client():
    return TestClient(api_app)


@pytest.fixture
def stream_client():
    return TestClient(stream_app)


def make_user(client=None):
    _counter["n"] += 1
    n = _counter["n"]
    c = client or TestClient(api_app)
    resp = c.post(
        "/api/v1/auth/register",
        json={
            "email": f"user{n}@example.com",
            "password": "kata-sandi-kuat-123",
            "accept_terms": True,
        },
    )
    assert resp.status_code == 201, resp.text
    return c, resp.json()["user"]


@pytest.fixture
def user_a():
    return make_user()


@pytest.fixture
def user_b():
    return make_user()


def make_wav_bytes(duration_sec: float = 2.0, freq: float = 440.0) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        frames = b"".join(
            struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / 16000)))
            for i in range(int(duration_sec * 16000))
        )
        wf.writeframes(frames)
    return buffer.getvalue()


def upload_meeting(client, wav: bytes | None = None, title="Rapat uji"):
    wav = wav if wav is not None else make_wav_bytes()
    resp = client.post(
        "/api/v1/meetings",
        json={"title": title, "source": "upload", "language": "auto", "use_kb": True},
    )
    assert resp.status_code == 201, resp.text
    meeting_id = resp.json()["id"]
    resp = client.post(
        f"/api/v1/meetings/{meeting_id}/upload-url",
        json={"filename": "rapat.wav", "content_type": "audio/wav",
              "size_bytes": len(wav)},
    )
    assert resp.status_code == 200, resp.text
    url = resp.json()["url"]
    resp = client.put(url, content=wav, headers={"Content-Type": "audio/wav"})
    assert resp.status_code == 200, resp.text
    resp = client.post(f"/api/v1/meetings/{meeting_id}/complete-upload", json={})
    assert resp.status_code == 202, resp.text
    return meeting_id, resp.json()


def parse_sse(text: str) -> list[tuple[str, dict]]:
    import json

    events = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        event = "message"
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
        events.append((event, json.loads(data) if data else {}))
    return events
