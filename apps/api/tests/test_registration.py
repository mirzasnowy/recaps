"""Closing registration must leave established accounts usable."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.main import app
from app.models import EmailToken, PlanMeter, SessionRow, User
from app.routers import auth


def test_production_registration_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("REGISTRATION_ENABLED", raising=False)
    assert not Settings(_env_file=None, app_env="prod").registration_open
    assert Settings(_env_file=None, app_env="dev").registration_open
    monkeypatch.setenv("REGISTRATION_ENABLED", "true")
    assert Settings(_env_file=None, app_env="prod").registration_open


def test_last_seat_is_claimed_only_once(client):
    with SessionLocal() as db:
        old = datetime.now(UTC) - timedelta(hours=2)
        db.add_all([User(email=f"seat{i}@example.org", email_verified_at=old,
                         created_at=old) for i in range(18)])
        db.add(User(email="pending@example.org"))
        db.add(User(email="internal@example.org", is_internal=True, created_at=old))
        db.add(User(email="expired@example.org", created_at=old))
        db.commit()
    options = client.get("/api/v1/auth/options").json()
    assert (options["registration_remaining"], options["registration_limit"]) == (1, 20)
    start = Barrier(2)

    def register(i):
        with TestClient(app) as browser:
            start.wait(timeout=5)
            return browser.post("/api/v1/auth/register", json={
                "email": f"last{i}@example.org", "password": "seat-test-password",
            })

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(register, range(2)))
    assert sorted(r.status_code for r in results) == [201, 409]
    rejected = next(r for r in results if r.status_code == 409)
    assert rejected.json()["error"]["code"] == "registration_full"
    options = client.get("/api/v1/auth/options").json()
    assert options["registration_open"] is False and options["registration_remaining"] == 0


def test_expired_registration_releases_email_and_seat(client):
    account = {"email": "renew@example.org", "password": "example-password"}
    original = client.post("/api/v1/auth/register", json=account).json()
    with SessionLocal() as db:
        db.execute(update(User).where(User.email == account["email"]).values(
            created_at=datetime.now(UTC) - timedelta(hours=1)))
        db.commit()
    assert client.get("/api/v1/auth/options").json()["registration_remaining"] == 20
    assert client.post("/api/v1/auth/verify-email", json={
        "token": original["dev_verify_token"],
    }).status_code == 400
    renewed = client.post("/api/v1/auth/register", json=account)
    assert renewed.status_code == 201
    assert renewed.json()["user"]["id"] != original["user"]["id"]


def test_scheduled_cleanup_removes_only_expired_public_accounts():
    from app.jobs.expire_registrations import main

    old = datetime.now(UTC) - timedelta(minutes=61)
    with SessionLocal() as db:
        db.add_all([
            User(email="expired@example.org", created_at=old),
            User(email="active@example.org", created_at=old, email_verified_at=old),
            User(email="new@example.org"),
            User(email="qa@example.org", created_at=old, is_internal=True),
        ])
        db.commit()
    main()
    with SessionLocal() as db:
        assert set(db.scalars(select(User.email))) == {
            "active@example.org", "new@example.org", "qa@example.org",
        }


@pytest.mark.parametrize("kind", ["verify", "reset"])
def test_email_link_expires_before_account_change(client, kind):
    account = {"email": "link@example.org", "password": "test-initial-password"}
    registered = client.post("/api/v1/auth/register", json=account).json()
    if kind == "reset":
        raw = client.post("/api/v1/auth/forgot-password", json={
            "email": account["email"],
        }).json()["dev_reset_token"]
        path, body = "reset-password", {"password": "test-replaced-password"}
    else:
        raw = registered["dev_verify_token"]
        path, body = "verify-email", {}
    with SessionLocal() as db:
        db.execute(update(EmailToken).where(EmailToken.kind == kind).values(
            expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()
    result = client.post(f"/api/v1/auth/{path}", json={"token": raw, **body})
    assert result.status_code == 400 and result.json()["error"]["code"] == "invalid_token"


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


def test_public_signup_requires_verification_before_session(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "smtp_host", "qa-smtp")
    delivery = MagicMock()
    monkeypatch.setattr(auth.email_service, "send_verify_email", delivery)
    account = {"email": "pending@example.org", "password": "example-only-password"}
    result = client.post("/api/v1/auth/register", json=account)
    assert result.status_code == 201
    assert get_settings().session_cookie_name not in client.cookies
    assert auth.VERIFICATION_COOKIE in client.cookies
    assert client.get("/api/v1/auth/verification-status").json() == {"status": "waiting"}
    assert client.get("/api/v1/me").status_code == 401
    blocked = client.post("/api/v1/auth/login", json=account)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "email_verification_required"
    raw = result.json()["dev_verify_token"]
    delivery.assert_called_once_with(account["email"], raw)
    assert client.post("/api/v1/auth/verify-email", json={"token": raw}).status_code == 200
    assert client.get("/api/v1/auth/verification-status").json() == {"status": "verified"}
    assert client.get("/api/v1/me").status_code == 401
    assert client.post("/api/v1/auth/login", json=account).status_code == 200
    assert client.get("/api/v1/me").json()["user"]["email_verified"] is True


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


def test_resend_immediately_keeps_seat_deadline_and_replaces_the_link(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "smtp_host", "qa-smtp")
    delivery = MagicMock(return_value=True)
    monkeypatch.setattr(auth.email_service, "send_verify_email", delivery)
    path = "/api/v1/auth"
    account = {"email": "wait@example.org", "password": "fixture-password-only"}
    response = client.post(f"{path}/register", json=account)
    first = response.json()["dev_verify_token"]
    with SessionLocal() as db:
        created = db.scalar(select(User.created_at))
    assert client.post(f"{path}/resend-verification").json() == {"status": "sent"}
    second = delivery.call_args.args[1]
    assert second != first
    assert client.get(f"{path}/verification-status").json() == {"status": "waiting"}
    assert client.post(f"{path}/resend-verification").json()["error"]["code"] == (
        "verification_resend_cooldown"
    )
    assert client.post(f"{path}/verify-email", json={"token": first}).status_code == 400
    with SessionLocal() as db:
        latest = db.scalar(select(EmailToken).where(EmailToken.used_at.is_(None)))
        assert latest.expires_at == created + timedelta(hours=1)
    with TestClient(app) as other:
        assert other.post(f"{path}/verify-email", json={"token": second}).status_code == 200
    assert client.get(f"{path}/verification-status").json() == {"status": "verified"}
    assert client.get("/api/v1/me").status_code == 401


def test_failed_resend_leaves_existing_link_usable(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "smtp_host", "qa-smtp")
    delivery = MagicMock(side_effect=[True, False])
    monkeypatch.setattr(auth.email_service, "send_verify_email", delivery)
    path = "/api/v1/auth"
    result = client.post(f"{path}/register", json={
        "email": "mail-fail@example.org", "password": "fixture-password-only",
    })
    assert client.post(f"{path}/resend-verification").status_code == 503
    assert client.post(f"{path}/verify-email", json={
        "token": result.json()["dev_verify_token"],
    }).status_code == 200


def test_unverified_seat_is_released_at_exact_hour_without_waiting_for_cleanup():
    from app.services.registration import next_seat_release_ms, remaining_seats, remove_expired

    now = datetime.now(UTC)
    with SessionLocal() as db, db.begin():
        reserved = User(email="cutoff@example.org", created_at=now - timedelta(hours=1))
        verified = User(email="kept@example.org", created_at=now - timedelta(hours=2),
                        email_verified_at=now - timedelta(hours=2))
        db.add_all([reserved, verified])
        db.flush()
        early = now - timedelta(milliseconds=1)
        assert remaining_seats(db, now=early) == 18
        assert next_seat_release_ms(db, early) == 1
        assert remaining_seats(db, now=now) == 19
        assert next_seat_release_ms(db, now) is None
        assert remove_expired(db) == 1
        assert remaining_seats(db, now=now) == 19


def test_verified_signed_in_status_without_registration_cookie(client, user_a):
    assert client.get("/api/v1/auth/verification-status").json() == {"status": "unknown"}
    _, account = user_a
    with SessionLocal() as db, db.begin():
        user = db.scalar(select(User).where(User.email == account["email"]))
        user.email_verified_at = datetime.now(UTC)
    signed_in = client.post("/api/v1/auth/login", json={
        "email": account["email"], "password": "kata-sandi-kuat-123",
    })
    assert signed_in.status_code == 200
    assert auth.VERIFICATION_COOKIE not in client.cookies
    assert client.get("/api/v1/auth/verification-status").json() == {"status": "signed_in"}
