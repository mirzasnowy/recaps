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
        redis_url="redis://:test-only@redis:6379/0",
        public_api_origin="https://recaps.example.org",
        embed_model_dir="./test-model",
        queue_mode="rq",
        s3_endpoint="https://objects.example.org",
        s3_access_key="test-only",
        s3_secret_key="test-only",
        storage_signing_secret="isolated-test-signing-material-32-bytes",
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
        ("redis_url", "redis://redis:6379/0"),
        ("redis_url", "redis://:change-this-in-production@redis:6379/0"),
        ("public_api_origin", "http://localhost:8000"),
        ("s3_access_key", ""),
        ("s3_secret_key", ""),
        ("embed_model_dir", ""),
        ("queue_mode", "auto"),
        ("s3_endpoint", "local"),
        ("queue_mode", "inline"),
        ("expose_dev_tokens", True),
        ("storage_signing_secret", ""),
        ("storage_signing_secret", "    dev-only-change-me    "),
        ("storage_signing_secret", "short"),
        ("smtp_host", ""),
        ("asr_engine", "fake"),
    ],
)
def test_reject_preview_settings(field, value):
    with pytest.raises(RuntimeError, match=field.upper()):
        production(**{field: value}).validate_production()


def test_settings_factory_rejects_omitted_storage_secret(monkeypatch):
    from app import config

    monkeypatch.delenv("STORAGE_SIGNING_SECRET", raising=False)
    values = production().model_dump(exclude={"storage_signing_secret"})
    # Exercise the cached settings factory used by API, stream and worker startup.
    monkeypatch.setattr(config, "Settings", lambda: Settings(_env_file=None, **values))
    config.get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError) as error:
            config.get_settings()
        assert str(error.value) == "Konfigurasi produksi belum siap: STORAGE_SIGNING_SECRET"
    finally:
        config.get_settings.cache_clear()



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


def test_readiness_hides_dependency_failures(monkeypatch, client):
    from app import main
    from app.services import embed, storage

    monkeypatch.setattr(main, "get_settings", production)
    monkeypatch.setattr(state, "redis_ready", lambda: True)
    monkeypatch.setattr(storage, "check_storage", lambda: True)
    monkeypatch.setattr(embed, "get_settings", production)
    monkeypatch.setattr(embed, "_embedder", None)
    with pytest.raises(RuntimeError):
        embed.get_embedder()
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded"}
    monkeypatch.setattr(embed, "get_embedder", lambda: embed.HashingEmbedder())
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_probes_inference_and_only_reuses_success(monkeypatch, client):
    from unittest.mock import Mock

    from app import main
    from app.services import embed, storage

    monkeypatch.setattr(main, "get_settings", production)
    monkeypatch.setattr(state, "redis_ready", lambda: True)
    monkeypatch.setattr(storage, "check_storage", lambda: True)
    monkeypatch.setattr(embed, "_verified_embedder", None)
    model = Mock()
    valid = [1.0] + [0.0] * (embed.DIM - 1)
    model.embed_query.side_effect = [
        ValueError("internal model detail"), [1.0], [0.0] * embed.DIM,
        [float("nan")] * embed.DIM, valid,
    ]
    monkeypatch.setattr(embed, "get_embedder", lambda: model)
    for _ in range(4):
        response = client.get("/readyz")
        assert response.status_code == 503
        assert response.json() == {"status": "degraded"}
    for _ in range(2):
        assert client.get("/readyz").status_code == 200
    assert model.embed_query.call_count == 5

    replacement = Mock()
    replacement.embed_query.return_value = []
    monkeypatch.setattr(embed, "get_embedder", lambda: replacement)
    assert client.get("/readyz").status_code == 503


def test_structured_logs_drop_raw_context():
    from app.observability import _add_context

    assert _add_context(None, None, {
        "event": "job_failed", "exc_info": True, "user_id": "private",
        "meeting_id": "private", "document_id": "private", "body": "private",
    }) == {"event": "job_failed"}


def test_login_limits_ignore_forwarded_headers(client, monkeypatch):
    from app.routers import auth

    keys = []

    def capture(key, *_args):
        keys.append(key)
        return True

    monkeypatch.setattr(auth, "hit_rate_limit", capture)
    for address in ["192.0.2.1", "10.0.0.1"]:
        client.post("/api/v1/auth/login", headers={"X-Forwarded-For": address},
                    json={"email": "first@example.org", "password": "test-only"})
    client.post("/api/v1/auth/login", json={"email": "second@example.org", "password": "test-only"})
    assert keys[0] == keys[2] == keys[4]
    assert keys[1] == keys[3] != keys[5]
    assert all("@" not in key for key in keys)
