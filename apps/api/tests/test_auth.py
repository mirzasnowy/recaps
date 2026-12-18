"""Auth: rate limit login, sesi kedaluwarsa, token dicabut, logout, error seragam."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import SessionRow, User


def test_health_ready_metrics(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    ready = client.get("/readyz")
    assert ready.status_code == 200, ready.text
    assert ready.json()["embedder"] == "hashing-384-fallback"
    assert ready.json()["llm_model_qa"] == "extractive-fallback"
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "http_request_duration_seconds" in metrics.text


def test_register_verify_login_logout():
    c = TestClient(app)
    resp = c.post(
        "/api/v1/auth/register",
        json={"email": "baru@example.com", "password": "kata-sandi-kuat-123"},
    )
    assert resp.status_code == 201, resp.text
    assert "recaps_session" in resp.headers.get("set-cookie", "")
    assert "HttpOnly" in resp.headers.get("set-cookie", "")
    token = resp.json()["dev_verify_token"]
    assert c.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert c.get("/api/v1/me").json()["user"]["email_verified"] is True
    # Token sekali pakai.
    assert c.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400

    assert c.post("/api/v1/auth/logout", json={}).status_code == 200
    assert c.get("/api/v1/me").status_code == 401
    with SessionLocal() as db:
        assert db.execute(select(SessionRow)).scalars().all() == []

    resp = c.post(
        "/api/v1/auth/login",
        json={"email": "baru@example.com", "password": "kata-sandi-kuat-123"},
    )
    assert resp.status_code == 200
    assert c.get("/api/v1/me").status_code == 200


def test_login_rate_limit_sixth_attempt_blocked(user_a):
    _c, user = user_a
    c = TestClient(app)
    for _ in range(5):
        resp = c.post(
            "/api/v1/auth/login",
            json={"email": user["email"], "password": "salah-terus-123"},
        )
        assert resp.status_code == 401
    resp = c.post(
        "/api/v1/auth/login",
        json={"email": user["email"], "password": "kata-sandi-kuat-123"},
    )
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "rate_limited"


def test_expired_session_rejected(user_a):
    c, _user = user_a
    with SessionLocal() as db:
        row = db.execute(select(SessionRow)).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(days=1)
        db.commit()
    assert c.get("/api/v1/me").status_code == 401


def test_api_token_revoked_rejected(user_a):
    c, _user = user_a
    resp = c.post("/api/v1/api-tokens", json={"name": "extension"})
    assert resp.status_code == 201
    raw, token_id = resp.json()["token"], resp.json()["id"]
    bearer = TestClient(app)
    headers = {"Authorization": f"Bearer {raw}"}
    assert bearer.get("/api/v1/me", headers=headers).status_code == 200
    assert c.delete(f"/api/v1/api-tokens/{token_id}").status_code == 200
    assert bearer.get("/api/v1/me", headers=headers).status_code == 401


def test_forgot_and_reset_password(user_a):
    c, user = user_a
    # Respons sama untuk email tak terdaftar (tidak membocorkan).
    unknown = c.post("/api/v1/auth/forgot-password", json={"email": "tidakada@example.com"})
    assert unknown.status_code == 200
    assert "dev_reset_token" not in unknown.json()

    resp = c.post("/api/v1/auth/forgot-password", json={"email": user["email"]})
    token = resp.json()["dev_reset_token"]
    resp = c.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "kata-sandi-baru-456"},
    )
    assert resp.status_code == 200
    # Sesi lama dicabut.
    assert c.get("/api/v1/me").status_code == 401
    fresh = TestClient(app)
    assert fresh.post(
        "/api/v1/auth/login",
        json={"email": user["email"], "password": "kata-sandi-baru-456"},
    ).status_code == 200


def test_error_shape_uniform(client):
    resp = client.get("/api/v1/me")
    assert resp.status_code == 401
    body = resp.json()
    assert set(body["error"]) == {"code", "message", "request_id"}
    resp = client.post("/api/v1/auth/register", json={"email": "x", "password": "pendek"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
    resp = client.get("/api/v1/tidak-ada")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_google_oauth_not_configured(client):
    resp = client.get("/api/v1/auth/google", follow_redirects=False)
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "oauth_not_configured"


def test_google_oauth_redirect_state_cookie(client, monkeypatch):
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "google_client_id", "client-id-uji")
    monkeypatch.setattr(settings, "google_client_secret", "secret-uji")
    resp = client.get("/api/v1/auth/google", follow_redirects=False)
    assert resp.status_code == 302
    from urllib.parse import urlparse

    assert urlparse(resp.headers["location"]).hostname == "accounts.google.com"
    assert "state=" in resp.headers["location"]
    assert "recaps_oauth_state" in resp.headers.get("set-cookie", "")
    # Callback dengan state salah ditolak.
    resp = client.get("/api/v1/auth/google/callback?code=x&state=salah")
    assert resp.status_code == 400


def test_me_patch_and_consents(user_a):
    c, _user = user_a
    resp = c.patch(
        "/api/v1/me",
        json={"profile_text": "PM di proyek X", "default_mode": "private",
              "audio_retention_days": 30},
    )
    assert resp.status_code == 200
    assert resp.json()["user"]["profile_text"] == "PM di proyek X"
    resp = c.post(
        "/api/v1/consents", json={"kind": "recording_notice", "version": "1"}
    )
    assert resp.status_code == 201
    assert len(c.get("/api/v1/consents").json()["items"]) >= 1
    with SessionLocal() as db:
        assert db.execute(select(User)).scalar_one().default_mode == "private"
