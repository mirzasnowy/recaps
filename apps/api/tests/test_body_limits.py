from app import body_limits
from app.config import get_settings
from app.routers import billing
from app.services import storage


def streamed_chunks():
    yield b"a" * 64
    yield b"b" * 64


def test_global_body_cap_checks_declared_and_streamed_lengths(client, monkeypatch):
    monkeypatch.setattr(body_limits, "DEFAULT_BYTES", 100)
    headers = {"Content-Type": "application/json"}
    route = "/api/v1/auth/login"
    for response in (
        client.post(route, content=b" " * 101, headers=headers),
        client.post(route, content=streamed_chunks(), headers=headers),
    ):
        assert response.status_code == 413, response.text
        assert response.json()["error"]["code"] == "file_too_large"


def test_webhook_stops_before_signature_verification(client, monkeypatch):
    monkeypatch.setattr(body_limits, "STRIPE_BYTES", 100)
    calls = []
    monkeypatch.setattr(billing, "verify_stripe_signature", lambda *args: calls.append(args))
    route = "/api/v1/billing/webhook"
    headers = {"Content-Type": "application/json"}
    assert client.post(route, content=streamed_chunks(), headers=headers).status_code == 413
    assert client.post(route, content=b" " * 101, headers=headers).status_code == 413
    assert calls == []
    assert client.post(route, content=b"{}", headers=headers).status_code == 400
    assert len(calls) == 1


def test_local_upload_over_limit_leaves_no_partial_file(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 100)
    key = "test/body-limit"
    url = storage.presigned_put_url(key, "application/octet-stream", 128)
    response = client.put(url, content=streamed_chunks())
    assert response.status_code == 413, response.text
    target = storage.local_file_path(key)
    assert not target.exists()
    assert list(target.parent.glob(".upload-*")) == []
