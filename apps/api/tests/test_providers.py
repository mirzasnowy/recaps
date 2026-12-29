"""Provider eksternal dimock: LLM OpenAI-compatible, S3 presign, Stripe checkout."""

import httpx
import pytest

from app.config import get_settings
from app.services import storage
from app.services.llm.openai_client import OpenAiCompatibleClient


def _mock_client(monkeypatch, module, handler):
    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def factory(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(module.httpx, "Client", factory)


def test_openai_client_complete_retries_429(monkeypatch):
    from app.services.llm import openai_client

    monkeypatch.setattr(get_settings(), "llm_api_key", "sk-test")
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={"error": "slow down"})
        return httpx.Response(
            200,
            json={
                "model": "model-uji",
                "choices": [{"message": {"content": "halo"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            },
        )

    _mock_client(monkeypatch, openai_client, handler)
    monkeypatch.setattr(openai_client.time, "sleep", lambda _s: None)
    client = OpenAiCompatibleClient()
    result = client.complete(
        [{"role": "user", "content": "hai"}], model="model-uji", max_tokens=10
    )
    assert result.text == "halo"
    assert result.input_tokens == 10
    assert calls["n"] == 2


def test_openai_client_stream_parses_sse(monkeypatch):
    from app.services.llm import openai_client

    monkeypatch.setattr(get_settings(), "llm_api_key", "sk-test")
    body = (
        'data: {"choices":[{"delta":{"content":"Dead"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"line"}}],'
        '"usage":{"prompt_tokens":5,"completion_tokens":2}}\n\n'
        "data: [DONE]\n\n"
    )

    def handler(request):
        return httpx.Response(200, text=body,
                              headers={"Content-Type": "text/event-stream"})

    _mock_client(monkeypatch, openai_client, handler)
    client = OpenAiCompatibleClient()
    chunks = list(client.stream(
        [{"role": "user", "content": "hai"}], model="m", max_tokens=10
    ))
    assert "".join(chunks) == "Deadline"
    assert client.last_usage == (5, 2)


def test_s3_presigned_put_params(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "s3_endpoint", "http://localhost:9000")
    monkeypatch.setattr(settings, "s3_bucket", "recaps-audio")
    captured = {}

    class FakeS3:
        def generate_presigned_url(self, operation, Params, ExpiresIn):
            captured.update(operation=operation, params=Params, expires=ExpiresIn)
            return "https://storage.example/put"

    monkeypatch.setattr(storage, "_s3_client", FakeS3())
    url = storage.presigned_put_url("u/1/m/2/original", "audio/wav", 1234)
    assert url == "https://storage.example/put"
    assert captured["operation"] == "put_object"
    assert captured["params"]["Bucket"] == "recaps-audio"
    assert captured["params"]["ContentType"] == "audio/wav"
    assert captured["params"]["ContentLength"] == 1234
    assert captured["expires"] == 900
    monkeypatch.setattr(storage, "_s3_client", None)


def test_stripe_checkout_with_key(user_a, monkeypatch):
    from app.routers import billing

    settings = get_settings()
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_123")
    monkeypatch.setattr(settings, "stripe_price_plus", "price_plus_test")

    def handler(request):
        assert request.url.path == "/v1/checkout/sessions"
        return httpx.Response(
            200, json={"id": "cs_test_1", "url": "https://checkout.stripe.com/x"}
        )

    _mock_client(monkeypatch, billing, handler)
    c, _user = user_a
    resp = c.post("/api/v1/billing/checkout", json={"plan": "plus"})
    assert resp.status_code == 200, resp.text
    from urllib.parse import urlparse

    assert urlparse(resp.json()["checkout_url"]).hostname == "checkout.stripe.com"
    # Plan belum berubah sebelum webhook.
    assert c.get("/api/v1/me").json()["user"]["plan"] == "free"


def test_delete_me_requires_confirmation(user_a):
    c, _user = user_a
    assert c.delete("/api/v1/me").status_code == 422
    assert c.request("DELETE", "/api/v1/me", json={"password": "wrong"}).status_code == 403
    assert c.get("/api/v1/me").status_code == 200


@pytest.mark.parametrize("path", ["/healthz", "/readyz"])
def test_ops_endpoints(client, path):
    assert client.get(path).status_code == 200
