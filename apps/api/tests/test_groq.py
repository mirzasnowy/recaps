import json
import uuid

import httpx
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.jobs.common import replace_segments_and_chunks
from app.models import GroqCredential, Meeting, QaLog, UsageEvent
from app.services.asr.base import AsrSegment
from app.services.llm.account import PROVIDERS
from tests.conftest import parse_sse, upload_meeting

_, BASE, GROQ_MODEL = PROVIDERS["groq"]
GROQ_URL = BASE + "/chat/completions"

PATH = "/api/v1/settings/llm"


def test_account_groq_routes_jobs_and_questions_without_fallback(user_a, user_b, monkeypatch):
    browser, account = user_a
    other, _ = user_b
    uid = uuid.UUID(account["id"])
    key = "gsk_local_example_key_01234"
    monkeypatch.setattr(get_settings(), "byok_encryption_key", SecretStr(Fernet.generate_key()))
    original_client = httpx.Client
    requests = []
    fail = False

    def transport(request):
        assert str(request.url) == GROQ_URL
        assert request.headers["Authorization"] == f"Bearer {key}"
        body = json.loads(request.content)
        assert body["model"] == GROQ_MODEL
        prompt = body["messages"][-1]["content"]
        requests.append(prompt)
        if fail:
            return httpx.Response(429)
        if prompt == "Reply with OK.":
            text = "OK"
        elif "TRANSKRIP" in prompt:
            text = json.dumps({"summary_md": "Ringkasan baru yang disintesis.",
                               "action_items": [{"owner": "Rina", "task": "Kirim laporan",
                                                 "due": "Jumat"}]})
        elif "Jumat" not in prompt:
            text = '{"answers":[]}'
        else:
            ref = "K1" if "policy" in prompt else "L1" if "[L1]" in prompt else "T1"
            text = json.dumps({"answers": [{"index": 1, "answer": "Tenggatnya hari Jumat.",
                                           "ref": ref, "quote": "Rina mengirim laporan Jumat."}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}],
                                         "usage": {"prompt_tokens": 41, "completion_tokens": 20}})

    monkeypatch.setattr(httpx, "Client", lambda **kw: original_client(
        **kw, transport=httpx.MockTransport(transport)))
    saved = browser.put(PATH, json={"provider": "groq", "model": GROQ_MODEL,
                                    "storage": "server", "key": key})
    assert saved.status_code == 200 and key not in saved.text
    assert saved.json()["connection"]["last_four"] == key[-4:]
    assert not saved.json()["connection"]["connected"]
    assert other.get(PATH).json()["connection"] is None
    assert browser.post(PATH + "/test").json()["connection"]["connected"]
    assert browser.post("/api/v1/auth/logout").status_code == 200
    assert browser.post("/api/v1/auth/login", json={
        "email": account["email"], "password": "kata-sandi-kuat-123",
    }).status_code == 200
    assert browser.get(PATH).json()["connection"]["connected"]
    with SessionLocal() as db:
        assert key.encode() not in db.get(GroqCredential, uid).ciphertext

    uploaded_id, _ = upload_meeting(browser)
    summary = browser.get(f"/api/v1/meetings/{uploaded_id}/summary").json()
    assert summary["summary_md"] == "Ringkasan baru yang disintesis."
    assert summary["action_items"][0]["owner"] == "Rina"
    with SessionLocal() as db, db.begin():
        mid = uuid.UUID(uploaded_id)
        meeting = db.get(Meeting, mid)
        replace_segments_and_chunks(db, meeting, [AsrSegment(6300, 9000, "Rina mengirim laporan Jumat.")])
    path = f"/api/v1/meetings/{uploaded_id}/ask"
    for mode in ["post", "live"]:
        events = dict(parse_sse(browser.post(path, json={
            "question": "Kapan Rina mengirim laporan?", "mode": mode,
        }).text))
        assert "Tenggatnya hari Jumat." in events["token"]["t"]
        cite, = events["citations"]["items"]
        assert cite["start_ms"] == 6300
        assert cite["quote"] == "Rina mengirim laporan Jumat."

    assert browser.post("/api/v1/documents/note", json={
        "title": "policy", "text": "Rina mengirim laporan Jumat.",
    }).status_code < 300
    kb = dict(parse_sse(browser.post("/api/v1/ask", json={
        "question": "Kapan laporan menurut policy?", "use_kb": True,
    }).text))
    assert "Tenggatnya hari Jumat." in kb["token"]["t"]
    assert kb["citations"]["items"][0]["type"] == "document"
    with SessionLocal() as db:
        assert set(db.scalars(select(QaLog.model))) == {f"groq/{GROQ_MODEL}"}
        assert db.scalar(select(func.sum(UsageEvent.amount)).where(
            UsageEvent.kind == "llm_in_tokens", UsageEvent.user_id == uid)) == 4 * 41
    before = len(requests)
    edit_path = f"/api/v1/meetings/{uploaded_id}"
    assert browser.patch(edit_path + "/segments/0", json={"text": "Koreksi lokal."}).is_success
    assert browser.get(edit_path + "/summary").json() == summary
    assert browser.get(edit_path + "/transcript").json()["version"] == 1
    assert len(requests) == before
    fail = True
    failed = dict(parse_sse(browser.post(path, json={
        "question": "Kapan laporan dikirim?", "mode": "post",
    }).text))
    assert failed["error"]["code"] == "account_llm_unavailable" and "token" not in failed
    assert browser.delete(PATH).json()["connection"] is None
