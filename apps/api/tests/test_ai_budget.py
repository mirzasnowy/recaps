from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import AiSpend
from app.services.llm import get_llm_client
from app.services.llm.base import LlmUnavailable
from app.services.llm.budget import reserve
from app.services.llm.openai_client import OpenAiCompatibleClient
from tests.test_production import production

MESSAGES = [{"role": "user", "content": "abcd"}]


@pytest.fixture
def budget(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_monthly_usd", Decimal("0.0004"))
    monkeypatch.setattr(settings, "llm_input_per_million", Decimal(1))
    monkeypatch.setattr(settings, "llm_output_per_million", Decimal(2))
    monkeypatch.setattr(settings, "llm_api_key", "test")
    return settings


def test_concurrent_holds_and_partial_settlement(budget):
    def attempt(_):
        try:
            return reserve(MESSAGES, 50)
        except LlmUnavailable:
            return None
    with ThreadPoolExecutor(6) as executor:
        accepted = list(filter(None, executor.map(attempt, range(10))))
    assert len(accepted) == 2
    accepted[0].settle({"prompt_tokens": 10, "completion_tokens": 5})
    accepted[1].settle(None)
    with SessionLocal() as db:
        row = db.scalar(select(AiSpend))
        assert (row.attempts, row.reported, row.committed) == (2, 20, 220)
    assert reserve(MESSAGES, 40).amount == 180
    with pytest.raises(LlmUnavailable):
        reserve(MESSAGES, 1)


def test_no_provider_traffic_when_over_limit(budget, monkeypatch):
    budget.llm_monthly_usd = Decimal("0.0001")
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **kw: pytest.fail("network"))
    client = get_llm_client()
    assert isinstance(client, OpenAiCompatibleClient)
    assert client is not get_llm_client()
    with pytest.raises(LlmUnavailable):
        client.complete(MESSAGES, model="test", max_tokens=1)
    with pytest.raises(LlmUnavailable):
        list(client.stream(MESSAGES, model="test", max_tokens=1))


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("status", [429, 503])
def test_budget_stops_third_provider_attempt(budget, monkeypatch, streaming, status):
    calls = []

    def unavailable(self, request, **kwargs):
        calls.append(request.method)
        return httpx.Response(status, request=request)

    monkeypatch.setattr(httpx.Client, "send", unavailable)
    monkeypatch.setattr("app.services.llm.openai_client.time.sleep", lambda _: None)
    client = get_llm_client()
    with pytest.raises(LlmUnavailable, match="bulan ini habis"):
        if streaming:
            list(client.stream(MESSAGES, model="test", max_tokens=50))
        else:
            client.complete(MESSAGES, model="test", max_tokens=50)
    assert calls == ["POST", "POST"]
    with SessionLocal() as db:
        row = db.scalar(select(AiSpend))
        assert (row.attempts, row.reported, row.committed) == (2, 0, 400)


def test_provider_overage_blocks_further_calls(budget):
    reserve(MESSAGES, 50).settle({"prompt_tokens": 350, "completion_tokens": 50})
    with pytest.raises(LlmUnavailable, match="bulan ini habis"):
        reserve(MESSAGES, 1)
    with SessionLocal() as db:
        row = db.scalar(select(AiSpend))
        assert (row.attempts, row.reported, row.committed) == (1, 450, 450)


def test_paid_production_requires_explicit_limits():
    with pytest.raises(RuntimeError, match="LLM_MONTHLY_USD"):
        production(llm_api_key="test").validate_production()
    production(llm_api_key="test", llm_monthly_usd=1, llm_input_per_million=1,
               llm_output_per_million=2).validate_production()
