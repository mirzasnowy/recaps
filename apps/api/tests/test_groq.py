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
from app.services.llm.account import PROVIDERS, list_text_models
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
                               "action_items": [{"owner": "Budi", "task": "Kirim laporan",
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
    assert summary["action_items"][0]["owner"] == "Budi"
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


def test_browser_key_never_persists_and_uses_selected_provider(user_a, monkeypatch):
    browser, account = user_a
    key = "qa-browser-only-0456"
    calls = []
    original_client = httpx.Client

    def transport(request):
        assert request.url.host == "api.openai.com"
        assert request.headers["Authorization"] == f"Bearer {key}"
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [
                {"id": "gpt-4o-mini"}, {"id": "whisper-1"}, {"id": "text-embedding-3-small"},
            ]})
        data = json.loads(request.content)
        calls.append(data["model"])
        assert data["model"] == "gpt-4o-mini"
        reply = (
            '{"summary_md":"Keputusan dan tindak lanjut.","action_items":'
            '[{"task":"Siapkan dokumen","owner":"Nama Fiktif","due":"31 Januari"}]}'
            if "TRANSKRIP" in data["messages"][-1]["content"] else "OK"
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}],
                                         "usage": {"prompt_tokens": 5, "completion_tokens": 4}})

    monkeypatch.setattr(httpx, "Client", lambda **kw: original_client(
        **kw, transport=httpx.MockTransport(transport)))
    saved = browser.put(PATH, json={"provider": "openai", "model": "gpt-4o-mini",
                                    "last_four": "0456"})
    assert saved.json()["connection"]["storage"] == "browser"
    assert key not in saved.text
    with SessionLocal() as db:
        assert db.get(GroqCredential, uuid.UUID(account["id"])).ciphertext == b""
    assert browser.post(PATH + "/test").status_code == 409
    headers = {"X-Recaps-AI-Key": key}
    draft = browser.post(PATH + "/models", json={"provider": "openai", "key": key})
    assert draft.json() == {"models": ["gpt-4o-mini"]}
    stored_models = browser.post(PATH + "/models", json={"provider": "openai"}, headers=headers)
    assert stored_models.json() == {"models": ["gpt-4o-mini"]}
    assert browser.post(PATH + "/test", headers=headers).json()["connection"]["connected"]
    mid, _ = upload_meeting(browser)
    summary = f"/api/v1/meetings/{mid}/summary"
    assert browser.get(summary).status_code == 404
    assert browser.post(summary).status_code == 409
    generated = browser.post(summary, headers=headers).json()
    assert generated["model"] == "openai/gpt-4o-mini"
    assert generated["action_items"][0]["owner"] is None
    assert generated["action_items"][0]["due"] is None
    assert calls == ["gpt-4o-mini", "gpt-4o-mini"]


def test_model_catalog_adapters_use_native_shapes(monkeypatch):
    original_client = httpx.Client
    seen = []

    def transport(request):
        seen.append(request.url.path)
        if request.url.host == "generativelanguage.googleapis.com":
            assert request.url.path == "/v1beta/models"
            assert request.headers["x-goog-api-key"] == "synthetic-key"
            assert "Authorization" not in request.headers
            if request.url.params.get("pageToken") == "page2":
                return httpx.Response(200, json={"models": [
                    {"name": "models/gemini-text-2", "supportedGenerationMethods": ["generateContent"]},
                ]})
            return httpx.Response(200, json={"models": [
                {"name": "models/gemini-text-1", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/embedding", "supportedGenerationMethods": ["embedContent"]},
            ], "nextPageToken": "page2"})
        assert request.url.host == "openrouter.ai"
        assert request.url.path == "/api/v1/models/user"
        assert request.headers["Authorization"] == "Bearer synthetic-key"
        return httpx.Response(200, json={"data": [
            {"id": "vendor/text:free", "architecture": {"output_modalities": ["text"]}},
            {"id": "vendor/generator", "architecture": {"output_modalities": ["audio"]}},
        ]})

    monkeypatch.setattr(httpx, "Client", lambda **kw: original_client(
        **kw, transport=httpx.MockTransport(transport)))
    assert list_text_models("gemini", "synthetic-key") == ["gemini-text-1", "gemini-text-2"]
    assert list_text_models("openrouter", "synthetic-key") == ["vendor/text:free"]
    assert len(seen) == 3


def test_same_grounded_answer_with_server_browser_and_provider_failure(user_a, monkeypatch):
    browser, account = user_a
    monkeypatch.setattr(get_settings(), "byok_encryption_key", SecretStr(Fernet.generate_key()))
    mid, _ = upload_meeting(browser)
    uid = uuid.UUID(account["id"])
    usable = "synthetic-browser-key-8741"
    server = "synthetic-server-key-8741"
    with SessionLocal() as db, db.begin():
        meeting = db.get(Meeting, uuid.UUID(mid))
        replace_segments_and_chunks(db, meeting, [
            AsrSegment(6000, 12000, "Keputusan pertama, pendaftaran publik tetap ditutup."),
            AsrSegment(15000, 21000, "Keputusan kedua, Luna menguji login dan unggah hari Jumat."),
        ])

    failures = 0
    retry_partial = False
    used = []
    original_client = httpx.Client

    def transport(request):
        nonlocal failures, retry_partial
        key = request.headers["Authorization"].removeprefix("Bearer ")
        used.append(key)
        data = json.loads(request.content)
        assert data["model"] == GROQ_MODEL
        if failures and key == server:
            failures -= 1
            return httpx.Response(503)
        prompt = data["messages"][-1]["content"]
        if "Reply with OK" in prompt:
            result = "OK"
        elif "PERTANYAAN:" not in prompt:
            result = "Pintu pendaftaran tetap tertutup. Luna menguji pada Jumat."
        else:
            assert "Luna menguji login dan unggah hari Jumat" in prompt
            if "1. Apa keputusan pertama" in prompt:
                assert "pendaftaran publik tetap ditutup" in prompt
            elif "2. keputusan kedua dalam rapat ini" in prompt:
                assert "pendaftaran publik tetap ditutup" not in prompt
            answers = [
                {"index": 1, "ref": "T1", "answer": "Publik belum boleh mendaftar.",
                 "quote": "pendaftaran publik tetap ditutup"},
                {"index": 2, "ref": "T2", "answer": "Luna mengecek akses dan unggahan pada Jumat.",
                 "quote": "Luna menguji login dan unggah hari Jumat"},
            ]
            if "dua keputusan" in prompt.lower():
                answers[1]["index"] = 1
            if retry_partial:
                retry_partial = False
                answers[1]["ref"] = "T1"
                answers[1]["quote"] = answers[0]["quote"]
            result = "Output JSON\n" + json.dumps({"answers": answers})
        return httpx.Response(200, json={"choices": [{"message": {"content": result}}],
                                         "usage": {"prompt_tokens": 11, "completion_tokens": 9}})

    monkeypatch.setattr(httpx, "Client", lambda **kw: original_client(
        **kw, transport=httpx.MockTransport(transport)))
    path = f"/api/v1/meetings/{mid}/ask"
    settings = {"provider": "groq", "model": GROQ_MODEL}
    question = "Apa keputusan pertama dan keputusan kedua dalam rapat ini? Sertakan sitasi timestamp."
    headers = {"X-Recaps-AI-Key": usable, "X-Recaps-AI-Model": "groq/" + GROQ_MODEL}

    def assert_answer(source, request_headers=None):
        result = dict(parse_sse(browser.post(path, headers=request_headers, json={
            "question": question, "mode": "post",
        }).text))
        assert "Publik belum boleh mendaftar." in result["token"]["t"]
        assert "Luna mengecek akses dan unggahan pada Jumat." in result["token"]["t"]
        first, second = result["citations"]["items"]
        assert (first["start_ms"], second["start_ms"]) == (6000, 15000)
        assert second["quote"] == "Luna menguji login dan unggah hari Jumat"
        assert result["done"]["outcome"] == "answered"
        assert result["done"]["source"] == source
        assert result["done"]["model"] == "groq/" + GROQ_MODEL

    browser.put(PATH, json={**settings, "storage": "browser", "last_four": "8741"})
    retry_partial = True
    assert_answer("browser", headers)
    assert used == [usable, usable]
    retry_partial = True
    bundled = dict(parse_sse(browser.post(path, headers=headers, json={
        "question": "Sebutkan dua keputusan.", "mode": "post",
    }).text))
    assert [c["start_ms"] for c in bundled["citations"]["items"]] == [6000, 15000]
    assert "Luna mengecek akses dan unggahan pada Jumat." in bundled["token"]["t"]
    browser.put(PATH, json={**settings, "storage": "server", "key": server})
    assert_answer("server")
    assert_answer("server", headers)
    failures = 1
    assert_answer("browser", headers)
    assert used[-2:] == [server, usable]
    with SessionLocal() as db, db.begin():
        db.delete(db.get(GroqCredential, uid))
    assert_answer("browser", headers)
    result = browser.post("/api/v1/device/assist", headers=headers, json={
        "question": question, "context": "Pendaftaran ditutup dan Luna menguji.",
        "excerpts": [
            {"start_ms": 6000, "end_ms": 12000,
             "text": "Keputusan pertama, pendaftaran publik tetap ditutup."},
            {"start_ms": 15000, "end_ms": 21000,
             "text": "Keputusan kedua, Luna menguji login dan unggah hari Jumat."},
        ],
    })
    assert "Luna mengecek akses dan unggahan pada Jumat." in result.json()["text"]
    assert result.json()["citations"][1]["start_ms"] == 15000
    assert result.json()["source"] == "browser"
    local = dict(parse_sse(browser.post(path, json={
        "question": question, "mode": "post",
    }).text))
    assert local["done"]["model"] == "extractive-fallback"
    assert local["done"]["source"] is None
    with SessionLocal() as db:
        assert db.scalar(select(func.sum(UsageEvent.amount)).where(
            UsageEvent.user_id == uid, UsageEvent.kind == "llm_in_tokens",
        )) == 99


def test_groq_project_rejection_is_removed_from_that_key_catalog(user_a, monkeypatch):
    from types import SimpleNamespace

    from app.services.llm import account

    browser, _ = user_a
    key = "test-recaps-model-plan"
    listed_only = "listed-but-denied"
    cache = {}
    original_client = httpx.Client

    def transport(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [
                {"id": GROQ_MODEL}, {"id": listed_only}, {"id": "retired", "active": False},
            ]})
        if json.loads(request.content)["model"] == listed_only:
            return httpx.Response(403, json={"error": {"code": "model_permission_blocked_project"}})
        return httpx.Response(200, json={
            "model": GROQ_MODEL,
            "choices": [{"message": {"content": "OK"}}],
        })

    monkeypatch.setattr(account, "get_redis", lambda: SimpleNamespace(
        setex=lambda name, ttl, value: cache.update({name: value}),
        mget=lambda keys: [cache.get(name) for name in keys],
    ))
    monkeypatch.setattr(
        httpx, "Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(transport), **kwargs),
    )
    headers = {"X-Recaps-AI-Key": key}
    input_model = {"provider": "groq", "storage": "browser", "last_four": key[-4:]}
    assert browser.put(PATH, json={**input_model, "model": listed_only}).is_success
    denied = browser.post(PATH + "/test", headers=headers)
    assert denied.status_code == 503
    assert "izin proyek" in denied.json()["error"]["message"]
    assert browser.post(PATH + "/models", json={"provider": "groq", "key": key}).json() == {
        "models": [GROQ_MODEL],
    }
    assert browser.post(PATH + "/models", json={"provider": "groq", "key": "different-key"}).json() == {
        "models": [listed_only, GROQ_MODEL],
    }
    assert browser.put(PATH, json={**input_model, "model": GROQ_MODEL}).is_success
    assert browser.post(PATH + "/test", headers=headers).json()["reported_model"] == GROQ_MODEL
