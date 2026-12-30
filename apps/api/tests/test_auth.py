"""Auth: rate limit login, sesi kedaluwarsa, token dicabut, logout, error seragam."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import ApiToken, SessionRow, User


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
    assert bearer.get("/api/v1/me", headers=headers).status_code == 403
    for path in ("me/export", "api-tokens", "usage", "meetings"):
        assert bearer.get(f"/api/v1/{path}", headers=headers).status_code == 403
    for path in ("api-tokens", "billing/checkout"):
        assert bearer.post(f"/api/v1/{path}", json={}, headers=headers).status_code == 403
    url = "/api/v1/meetings"
    assert bearer.post(url, json={"source": "upload"}, headers=headers).status_code == 403
    own = bearer.post(url, json={"source": "live"}, headers=headers)
    assert own.status_code == 201, own.text
    other = c.post(url, json={"source": "live"}).json()
    consent = {"kind": "recording_notice", "version": "1"}
    for meeting, code in ((own.json(), 201), (other, 404)):
        response = bearer.post("/api/v1/consents", headers=headers,
                               json={**consent, "meeting_id": meeting["id"]})
        assert response.status_code == code, response.text
    ticket = bearer.post("/api/v1/live/ws-ticket", headers=headers,
                         json={"meeting_id": own.json()["id"]})
    assert ticket.status_code == 200
    token = c.get(f"/api/v1/api-tokens/{token_id}").json()
    assert token["expires_at"] and token["last_used_at"]
    assert c.delete(f"/api/v1/api-tokens/{token_id}").status_code == 200
    assert bearer.get("/api/v1/me", headers=headers).status_code == 401


def test_extension_expiry_count_and_recent_sign_in(user_a):
    c, _ = user_a
    url = "/api/v1/api-tokens"
    tokens = [c.post(url, json={"name": "extension"}).json() for _ in range(3)]
    assert c.post(url, json={"name": "extra"}).status_code == 409
    with SessionLocal() as db:
        db.scalar(select(ApiToken).order_by(ApiToken.created_at)).created_at -= timedelta(days=31)
        db.commit()
    client = TestClient(app)
    response = client.post("/api/v1/meetings", json={"source": "live"},
                           headers={"Authorization": "Bearer " + tokens[0]["token"]})
    assert response.status_code == 401
    assert c.post(url, json={"name": "new"}).status_code == 201
    with SessionLocal() as db:
        db.scalar(select(SessionRow)).created_at -= timedelta(minutes=6)
        db.commit()
    assert c.post(url, json={"name": "old session"}).status_code == 403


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
    replay = c.post("/api/v1/auth/reset-password", json={
        "token": token, "password": "other-example-password",
    })
    assert replay.status_code == 400 and replay.json()["error"]["code"] == "invalid_token"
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


def test_active_sessions_are_scoped_and_a_revoked_browser_is_signed_out(client, user_a, user_b):
    first, account = user_a
    other, _ = user_b
    sessions = "/api/v1/auth/sessions"
    assert client.get(sessions).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": account["email"], "password": "kata-sandi-kuat-123",
    }).status_code == 200
    first_sessions = first.get(sessions).json()["sessions"]
    first_id = next(row["id"] for row in first_sessions if row["current"])
    second_id = next(row["id"] for row in first_sessions if not row["current"])
    assert {row["id"] for row in first_sessions} == {first_id, second_id}
    assert set(first_sessions[0]) == {"id", "created_at", "expires_at", "current", "device_label"}
    assert other.delete(f"{sessions}/{second_id}").status_code == 404
    assert first.delete(f"{sessions}/{first_id}").status_code == 409
    assert first.delete(f"{sessions}/{second_id}").status_code == 204
    assert client.get("/api/v1/me").status_code == 401
    assert first.get("/api/v1/me").status_code == 200


def test_repeated_login_replaces_cookie_and_caps_distinct_sessions(user_a, monkeypatch):
    from app.routers import auth

    first, account = user_a
    monkeypatch.setattr(auth, "MAX_BROWSER_SESSIONS", 3)
    sessions = "/api/v1/auth/sessions"
    login = {"email": account["email"], "password": "kata-sandi-kuat-123"}
    first_id = first.get(sessions).json()["sessions"][0]["id"]
    assert first.post("/api/v1/auth/login", json=login).status_code == 200
    active = first.get(sessions).json()["sessions"]
    assert len(active) == 1 and active[0]["id"] != first_id
    oldest = first
    for _ in range(3):
        latest = TestClient(app)
        assert latest.post("/api/v1/auth/login", json=login).status_code == 200
    assert oldest.get("/api/v1/me").status_code == 401
    assert len(latest.get(sessions).json()["sessions"]) == 3


def test_bulk_revocation_keeps_the_current_session_and_other_accounts(user_a, user_b):
    first, account = user_a
    second = TestClient(app)
    third = TestClient(app)
    sessions = "/api/v1/auth/sessions"
    login = {"email": account["email"], "password": "kata-sandi-kuat-123"}
    headers = {"User-Agent": "Mozilla/5.0 (iPhone) Version/18.0 Safari/604.1 personal-detail"}
    assert second.post("/api/v1/auth/login", json=login, headers=headers).status_code == 200
    assert third.post("/api/v1/auth/login", json=login).status_code == 200
    listed = first.get(sessions).json()["sessions"]
    assert len(listed) == 3
    assert any(row["device_label"] == "Safari di iPhone" for row in listed)
    assert first.delete(sessions).status_code == 204
    assert first.delete(sessions).status_code == 204
    remaining = first.get(sessions).json()["sessions"]
    assert len(remaining) == 1 and remaining[0]["current"]
    assert second.get("/api/v1/me").status_code == 401
    assert third.get("/api/v1/me").status_code == 401
    assert user_b[0].get("/api/v1/me").status_code == 200


def test_change_password_rotates_current_session_and_reset_revokes_all_browsers(user_a):
    first, account = user_a
    second = TestClient(app)
    old = "kata-sandi-kuat-123"
    changed = "kata-sandi-baru-456"
    assert second.post("/api/v1/auth/login", json={"email": account["email"], "password": old}).status_code == 200
    sessions = "/api/v1/auth/sessions"
    previous = next(row["id"] for row in first.get(sessions).json()["sessions"] if row["current"])
    response = first.post("/api/v1/auth/change-password", json={"current_password": old, "password": changed})
    assert response.status_code == 200
    active = first.get(sessions).json()["sessions"]
    assert len(active) == 1 and active[0]["current"] and active[0]["id"] != previous
    assert second.get("/api/v1/me").status_code == 401
    assert second.post("/api/v1/auth/login", json={"email": account["email"], "password": old}).status_code == 401
    assert second.post("/api/v1/auth/login", json={"email": account["email"], "password": changed}).status_code == 200
    reset = second.post("/api/v1/auth/forgot-password", json={"email": account["email"]})
    payload = {"token": reset.json()["dev_reset_token"], "password": "kata-sandi-reset-789"}
    assert second.post("/api/v1/auth/reset-password", json=payload).status_code == 200
    assert first.get("/api/v1/me").status_code == 401
    assert second.get("/api/v1/me").status_code == 401
    assert second.post("/api/v1/auth/reset-password", json=payload).status_code == 400
