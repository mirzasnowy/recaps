"""Closing registration must leave established accounts usable."""

from unittest.mock import MagicMock

from sqlalchemy import select

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.models import EmailToken, PlanMeter, SessionRow, User
from app.routers import auth


def test_production_registration_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("REGISTRATION_ENABLED", raising=False)
    assert not Settings(_env_file=None, app_env="prod").registration_open
    assert Settings(_env_file=None, app_env="dev").registration_open
    monkeypatch.setenv("REGISTRATION_ENABLED", "true")
    assert Settings(_env_file=None, app_env="prod").registration_open


def test_closed_registration_has_no_side_effects(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "registration_enabled", False)
    delivery = MagicMock()
    monkeypatch.setattr(auth.email_service, "send_verify_email", delivery)
    assert client.get("/api/v1/auth/options").json()["registration_open"] is False
    response = client.post("/api/v1/auth/register", json={
        "email": "closed@example.org", "password": "synthetic-test-password",
    })
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "registration_closed"
    assert "set-cookie" not in response.headers
    delivery.assert_not_called()
    with SessionLocal() as db:
        for model in (User, PlanMeter, EmailToken, SessionRow):
            assert db.scalar(select(model)) is None


def test_closed_registration_keeps_existing_logins(client, user_a, monkeypatch):
    _, user = user_a
    settings = get_settings()
    monkeypatch.setattr(settings, "registration_enabled", False)
    response = client.post("/api/v1/auth/login", json={
        "email": user["email"], "password": "kata-sandi-kuat-123",
    })
    assert response.status_code == 200
    assert client.post("/api/v1/auth/logout", json={}).status_code == 200

    monkeypatch.setattr(auth, "_google_configured", lambda: True)
    provider = MagicMock()
    provider.post.return_value.json.return_value = {"access_token": "fixture"}
    provider.get.return_value.json.return_value = {
        "sub": "fixture-account", "email": "fixture@example.org", "email_verified": True,
    }
    factory = MagicMock()
    factory.return_value.__enter__.return_value = provider
    monkeypatch.setattr(auth.httpx, "Client", factory)
    client.cookies.set("recaps_oauth_state", "fixture")
    callback = "/api/v1/auth/google/callback?code=test&state=fixture"
    assert client.get(callback, follow_redirects=False).status_code == 403
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.google_id == "fixture-account")) is None
        db.add(User(email="fixture@example.org", google_id="fixture-account"))
        db.commit()
    assert client.get(callback, follow_redirects=False).status_code == 302
    assert client.get("/api/v1/me").json()["user"]["email"] == "fixture@example.org"
