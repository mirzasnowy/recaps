"""Provider OpenAI-compatible: LLM_BASE_URL, LLM_API_KEY, model per tugas.

Timeout connect 5 dtk / read 60 dtk, retry maks 2 untuk 429 dan 5xx.
"""

import json
import time
from collections.abc import Iterator

import httpx

from app.config import get_settings
from app.observability import get_logger
from app.services.llm.base import LlmResult, LlmUnavailable
from app.services.llm.budget import reserve

log = get_logger("recaps.llm")


class OpenAiCompatibleClient:
    name = "openai_compatible"

    def __init__(self):
        settings = get_settings()
        self.base_url = settings.llm_base_url.rstrip("/")
        self.api_key = settings.llm_api_key

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def complete(self, messages, *, model, max_tokens, temperature=0.2) -> LlmResult:
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        last_error: Exception | None = None
        for attempt in range(3):  # 1 coba + maks 2 retry
            hold = reserve(messages, max_tokens)
            try:
                with httpx.Client(timeout=httpx.Timeout(60.0, connect=5.0)) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions",
                        headers=self._headers(),
                        json=payload,
                    )
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = LlmUnavailable(f"provider {resp.status_code}")
                    if attempt < 2:
                        time.sleep(0.5 * (2**attempt))
                        continue
                    raise last_error
                if resp.status_code >= 400:
                    raise LlmUnavailable(f"provider {resp.status_code}")
                data = resp.json()
                usage = data.get("usage") or {}
                hold.settle(usage)
                return LlmResult(
                    text=data["choices"][0]["message"]["content"] or "",
                    input_tokens=int(usage.get("prompt_tokens", 0)),
                    output_tokens=int(usage.get("completion_tokens", 0)),
                    model=data.get("model", model),
                )
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise LlmUnavailable("provider tidak terjangkau") from exc
        raise LlmUnavailable(str(last_error))

    def stream(self, messages, *, model, max_tokens, temperature=0.2) -> Iterator[str]:
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        # Usage token terakhir disimpan di atribut agar pemanggil bisa mencatat.
        self.last_usage = (0, 0)
        last_error: Exception | None = None
        for attempt in range(3):
            produced = False
            final_usage = None
            hold = reserve(messages, max_tokens)
            try:
                with (
                    httpx.Client(timeout=httpx.Timeout(60.0, connect=5.0)) as client,
                    client.stream(
                        "POST",
                        f"{self.base_url}/chat/completions",
                        headers=self._headers(),
                        json=payload,
                    ) as resp,
                ):
                    if resp.status_code == 429 or resp.status_code >= 500:
                        resp.read()
                        last_error = LlmUnavailable(f"provider {resp.status_code}")
                        if attempt < 2:
                            time.sleep(0.5 * (2**attempt))
                            continue
                        raise last_error
                    if resp.status_code >= 400:
                        resp.read()
                        raise LlmUnavailable(f"provider {resp.status_code}")
                    for line in resp.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        chunk = json.loads(data)
                        usage = chunk.get("usage")
                        if usage:
                            final_usage = usage
                            self.last_usage = (
                                int(usage.get("prompt_tokens", 0)),
                                int(usage.get("completion_tokens", 0)),
                            )
                        choices = chunk.get("choices") or []
                        if choices:
                            delta = choices[0].get("delta") or {}
                            text = delta.get("content") or ""
                            if text:
                                produced = True
                                yield text
                hold.settle(final_usage)
                return
            except httpx.HTTPError as exc:
                if produced:
                    raise LlmUnavailable("stream provider terputus") from exc
                last_error = exc
                if attempt < 2:
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise LlmUnavailable("provider tidak terjangkau") from exc
        raise LlmUnavailable(str(last_error))
