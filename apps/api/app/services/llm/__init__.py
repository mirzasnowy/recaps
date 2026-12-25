"""Pemilihan klien LLM: provider OpenAI-compatible atau ekstraktif."""

from app.config import get_settings
from app.services.llm.extractive import ExtractiveLlmClient
from app.services.llm.openai_client import OpenAiCompatibleClient


def get_llm_client():
    # Stream usage belongs to a single request, even when calls overlap.
    settings = get_settings()
    if settings.llm_provider.lower() == "extractive" or not settings.llm_api_key:
        return ExtractiveLlmClient()
    return OpenAiCompatibleClient()


def llm_model_name(kind: str) -> str:
    settings = get_settings()
    if isinstance(get_llm_client(), ExtractiveLlmClient):
        return "extractive-fallback"
    return settings.summary_model if kind == "summary" else settings.qa_model
