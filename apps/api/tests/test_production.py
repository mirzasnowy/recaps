"""Release guardrails, tested without contacting any production service."""

import pytest

from app.config import Settings
from app.errors import ApiError
from app.services import state


def production(**overrides):
    config = dict(
        app_env="prod",
        database_url="postgresql+psycopg://recaps@postgres/recaps",
        public_web_origin="https://recaps.example.org",
        redis_url="redis://redis:6379/0",
        queue_mode="rq",
        s3_endpoint="https://objects.example.org",
        s3_secret_key="",
        expose_dev_tokens=False,
        smtp_host="mail.example.org",
        smtp_from="Recaps <hello@example.org>",
        asr_engine="faster_whisper",
    )
    return Settings(**(config | overrides))


def test_production_config_and_secure_cookie(monkeypatch):
    from fastapi import Response

    from app.routers import auth

    settings = production()
    settings.validate_production()
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    response = Response()
    auth._set_session_cookie(response, "test-session")
    attributes = response.headers["set-cookie"].lower().split("; ")
    assert {"secure", "httponly", "samesite=lax"} <= set(attributes)


@pytest.mark.parametrize(
    "field,value",
    [
        ("public_web_origin", "http://localhost:3000"),
        ("public_web_origin", "https://recaps.example.org,*"),
        ("public_ws_url", "ws://localhost/ws/live"),
        ("database_url", "sqlite:///local.db"),
        ("redis_url", ""),
        ("s3_endpoint", "local"),
        ("queue_mode", "inline"),
        ("expose_dev_tokens", True),
        ("smtp_host", ""),
        ("asr_engine", "fake"),
    ],
)
def test_reject_preview_settings(field, value):
    with pytest.raises(RuntimeError, match=field.upper()):
        production(**{field: value}).validate_production()


def test_redis_outage_does_not_create_process_local_production_state(monkeypatch):
    monkeypatch.setattr(state, "get_settings", production)
    monkeypatch.setattr(state, "get_redis", lambda: None)
    assert not state.redis_ready()
    with pytest.raises(ApiError) as failure:
        state.hit_rate_limit("test", 2, 10)
    assert failure.value.status == 503
    with pytest.raises(ApiError):
        state.peek_rate_limit("test")
    with pytest.raises(ApiError):
        state.create_ws_ticket("a", "b")
    assert not state.ConnectionLease("live", "test", 1, 1, 90).acquire()


def test_frontend_counts_only_known_categories_and_origins(client):
    endpoint = "/api/v1/client-errors/"
    headers = {"Origin": "http://localhost:3000"}
    assert client.post(endpoint + "render").status_code == 403
    assert client.post(endpoint + "runtime", headers=headers).status_code == 204
    assert client.post(endpoint + "arbitrary", headers=headers).status_code == 422
    assert client.post(endpoint + "promise", headers={"Origin": "https://outside.invalid"}).status_code == 403


def test_exception_reports_omit_content():
    from app.observability import redact_event

    event = {"request": {"url": "secret"}, "user": "secret", "breadcrumbs": ["secret"],
             "exception": {"values": [{"type": "ValueError", "value": "secret",
                                        "stacktrace": {"frames": [{"lineno": 11, "vars": "secret"}]}}]}}
    safe = redact_event(event, None)
    assert "secret" not in str(safe)
    assert "ValueError" in str(safe)
    assert redact_event({"message": "secret"}, None) is None
