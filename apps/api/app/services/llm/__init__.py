"""Pemilihan klien LLM: provider OpenAI-compatible atau ekstraktif."""

from app.config import get_settings
from app.services.llm.extractive import ExtractiveLlmClient
from app.services.llm.openai_client import OpenAiCompatibleClient

_client = None


def get_llm_client():
    global _client
    if _client is None:
        settings = get_settings()
        provider = (settings.llm_provider or "").lower()
        if provider == "extractive" or not settings.llm_api_key:
            _client = ExtractiveLlmClient()
        else:
            _client = OpenAiCompatibleClient()
    return _client


def llm_model_name(kind: str) -> str:
    settings = get_settings()
    if isinstance(get_llm_client(), ExtractiveLlmClient):
        return "extractive-fallback"
    return settings.summary_model if kind == "summary" else settings.qa_model
