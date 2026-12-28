"""A single account text connection. Browser keys are transient request data."""

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import GroqCredential
from app.services.llm.base import LlmResult, LlmUnavailable
from app.services.state import get_redis

PROVIDERS = {
    "groq": ("Groq", "https://api.groq.com/openai/v1", "openai/gpt-oss-20b"),
    "openai": ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
               "gemini-2.5-flash"),
}


class AccountLlmUnavailable(LlmUnavailable):
    pass


def _catalog_json(response: httpx.Response, name: str) -> dict:
    if response.status_code in (401, 403):
        raise AccountLlmUnavailable(f"{name} menolak kunci atau izin model.")
    if response.status_code == 429:
        raise AccountLlmUnavailable(f"Batas permintaan {name} tercapai. Coba lagi nanti.")
    if not response.is_success:
        raise AccountLlmUnavailable(
            f"Daftar model {name} belum tersedia (HTTP {response.status_code})."
        )
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Expected catalog object")
    return data


def _gemini_catalog(client: httpx.Client, key: str) -> list[dict]:
    # Native models.list can identify supported generation methods.
    url = "https://generativelanguage.googleapis.com/v1beta/models"
    headers = {"x-goog-api-key": key}
    result = []
    cursor = None
    for _ in range(6):
        params = {"pageSize": 100}
        if cursor:
            params["pageToken"] = cursor
        payload = _catalog_json(client.get(url, params=params, headers=headers), "Google Gemini")
        rows = payload.get("models")
        if not isinstance(rows, list):
            raise ValueError("Missing Gemini models")
        for row in rows:
            if not isinstance(row, dict) or "generateContent" not in row.get(
                "supportedGenerationMethods", []
            ):
                continue
            resource = row.get("name")
            if isinstance(resource, str) and resource.startswith("models/"):
                result.append({"id": resource.removeprefix("models/")})
        cursor = payload.get("nextPageToken")
        if not cursor:
            return result
    raise AccountLlmUnavailable("Daftar model Google Gemini terlalu panjang. Coba lagi nanti.")


def _compatible_catalog(
    client: httpx.Client, provider_id: str, name: str, base: str, key: str,
) -> list:
    # OpenRouter exposes a key-specific view, including provider preferences.
    path = "/models/user" if provider_id == "openrouter" else "/models"
    response = client.get(base + path, headers={"Authorization": f"Bearer {key}"})
    rows = _catalog_json(response, name).get("data")
    if not isinstance(rows, list):
        raise ValueError("Missing compatible model list")
    return rows


GROQ_MODEL_DENIALS = {
    "model_permission_blocked_org", "model_permission_blocked_project",
    "model_decommissioned", "model_not_found",
}


def _availability_key(user_id: uuid.UUID, key: str, model: str) -> str:
    digest = hashlib.sha256(key.encode()).hexdigest()
    return f"ai:unavailable:{user_id}:groq:{digest}:{model}"


def _groq_model_denied(response: httpx.Response) -> bool:
    if response.status_code not in {400, 403, 404}:
        return False
    try:
        return response.json()["error"]["code"] in GROQ_MODEL_DENIALS
    except (ValueError, TypeError, KeyError):
        return False


def _filter_groq_denials(user_id: uuid.UUID, key: str, models: list[str]) -> list[str]:
    try:
        cache = get_redis()
        if cache is not None and models:
            entries = cache.mget([_availability_key(user_id, key, model) for model in models])
            return [model for model, denied in zip(models, entries, strict=True) if denied is None]
    except Exception:
        # A failed cache read does not change what the vendor listed.
        pass
    return models


def list_text_models(
    provider_id: str, key: str, *, user_id: uuid.UUID | None = None,
) -> list[str]:
    provider = providers().get(provider_id)
    if not provider:
        raise AccountLlmUnavailable("Pilih penyedia model bahasa.")
    name, base, _ = provider
    try:
        with httpx.Client(timeout=httpx.Timeout(12, connect=5), trust_env=False) as client:
            rows = (_gemini_catalog(client, key) if provider_id == "gemini"
                    else _compatible_catalog(client, provider_id, name, base, key))
        models = set()
        for row in rows:
            if not isinstance(row, dict) or row.get("active") is False:
                continue
            model = row.get("id")
            if not isinstance(model, str) or not re.fullmatch(r"[\w./:@~-]{1,128}", model):
                continue
            if re.search(
                r"(?:^|[-_/])(?:whisper|audio|transcribe|tts|orpheus|embedding|embed|image|realtime|"
                r"moderation|guard|safeguard|dall-e|veo|imagen|native-audio|robotics|rerank)"
                r"(?:$|[-_/.])", model, flags=re.I,
            ):
                continue
            architecture = row.get("architecture")
            output = (architecture.get("output_modalities")
                      if isinstance(architecture, dict) else None)
            if isinstance(output, list) and output and "text" not in output:
                continue
            models.add(model)
        catalog = sorted(models, key=str.casefold)
        if provider_id == "groq" and user_id is not None:
            return _filter_groq_denials(user_id, key, catalog)
        return catalog
    except httpx.RequestError as exc:
        raise AccountLlmUnavailable(f"Recaps tidak dapat terhubung ke {name}.") from exc
    except (ValueError, TypeError, AttributeError) as exc:
        raise AccountLlmUnavailable(f"Format daftar model {name} tidak sesuai.") from exc


def providers():
    result = dict(PROVIDERS)
    base = get_settings().byok_custom_base.rstrip("/")
    if base:
        url = urlsplit(base)
        if url.scheme == "https" and url.hostname and not (
            url.username or url.password or url.query or url.fragment
        ):
            result["custom"] = ("server lain", base, "")
    return result


def credential_cipher() -> Fernet:
    try:
        return Fernet(get_settings().byok_encryption_key.get_secret_value())
    except (ValueError, TypeError) as exc:
        raise AccountLlmUnavailable("Penyimpanan kunci server belum siap.") from exc


def encrypt_key(user_id: uuid.UUID, key: str) -> bytes:
    return credential_cipher().encrypt(user_id.bytes + key.encode())


@dataclass
class AccountLlm:
    row: GroqCredential
    browser_key: str = field(repr=False, default="")
    source: str | None = field(init=False, default=None)
    reported_model: str | None = field(init=False, default=None)

    @property
    def model_id(self) -> str:
        return f"{self.row.provider}/{self.row.model}"

    def _server_key(self):
        try:
            data = credential_cipher().decrypt(self.row.ciphertext)
            if not data.startswith(self.row.user_id.bytes):
                raise InvalidToken()
            return data[16:].decode()
        except (InvalidToken, UnicodeError) as exc:
            raise AccountLlmUnavailable("Kunci tidak dapat dibuka. Simpan ulang.") from exc

    def _key(self) -> str:
        if self.row.ciphertext and self.source != "browser":
            try:
                return self._server_key()
            except AccountLlmUnavailable:
                if not self.browser_key:
                    raise
        if self.browser_key:
            return self.browser_key
        raise AccountLlmUnavailable("Buka Recaps di browser yang menyimpan kunci koneksi AI.")

    def complete(self, messages, *, max_tokens, temperature=0.2, timeout=35) -> LlmResult:
        if self.row.ciphertext and self.source != "browser":
            try:
                result = self._complete(self._server_key(), messages, max_tokens, temperature,
                                        min(timeout, 8) if self.browser_key else timeout)
                self.source = "server"
                return result
            except AccountLlmUnavailable:
                if not self.browser_key:
                    raise
        if not self.browser_key:
            raise AccountLlmUnavailable("Buka Recaps di browser yang menyimpan kunci koneksi AI.")
        result = self._complete(self.browser_key, messages, max_tokens, temperature, timeout)
        self.source = "browser"
        return result

    def _complete(self, key, messages, max_tokens, temperature, timeout) -> LlmResult:
        provider = providers().get(self.row.provider)
        if not provider:
            raise AccountLlmUnavailable("Penyedia ini belum dikonfigurasi di Recaps.")
        label, base, _ = provider
        token_field = ("max_completion_tokens" if self.row.provider in {"groq", "openai"}
                       else "max_tokens")
        options = {"model": self.row.model, "messages": messages, token_field: max_tokens}
        if self.row.provider != "openai":
            options["temperature"] = temperature
        if self.row.provider == "groq" and self.row.model.startswith("openai/gpt-oss-"):
            options["reasoning_effort"] = "low"
        try:
            limits = httpx.Timeout(timeout, connect=min(5, timeout))
            with httpx.Client(timeout=limits, trust_env=False) as client:
                response = client.post(
                    base + "/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json=options,
                )
            if self.row.provider == "groq" and _groq_model_denied(response):
                try:
                    cache = get_redis()
                    if cache is not None:
                        denied_key = _availability_key(self.row.user_id, key, self.row.model)
                        cache.setex(denied_key, 900, "1")
                except Exception:
                    pass
                raise AccountLlmUnavailable(
                    "Model ini tidak tersedia untuk kunci Groq ini. "
                    "Periksa izin proyek atau pilih model lain."
                )
            if response.status_code in (401, 403):
                raise AccountLlmUnavailable(f"{label} menolak kunci atau izin model.")
            if response.status_code == 429:
                raise AccountLlmUnavailable(f"Kuota {label} tercapai. Periksa akun penyedia.")
            if response.status_code in (400, 404, 422):
                raise AccountLlmUnavailable(
                    f"{label} menolak permintaan (HTTP {response.status_code}). "
                    "Periksa model dan format yang didukung."
                )
            response.raise_for_status()
            body = response.json()
            usage = body.get("usage") or {}
            message = body["choices"][0]["message"]["content"]
            if not isinstance(message, str) or not message.strip():
                raise ValueError("Missing completion")
            actual = body.get("model")
            self.reported_model = (actual if isinstance(actual, str)
                                   and re.fullmatch(r"[\w./:@~-]{1,128}", actual) else None)
            return LlmResult(message, int(usage.get("prompt_tokens", 0)),
                             int(usage.get("completion_tokens", 0)),
                             f"{self.row.provider}/{self.reported_model}"
                             if self.reported_model else self.model_id)
        except httpx.HTTPStatusError as exc:
            raise AccountLlmUnavailable(
                f"{label} gagal menjawab (HTTP {exc.response.status_code})."
            ) from exc
        except httpx.RequestError as exc:
            raise AccountLlmUnavailable(f"Recaps tidak dapat terhubung ke {label}.") from exc
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            raise AccountLlmUnavailable(f"Format jawaban {label} tidak sesuai.") from exc


def for_account(
    db: Session, user_id: uuid.UUID, browser_key: str = "",
    browser_model: tuple[str, str] | None = None,
) -> AccountLlm | None:
    row = db.get(GroqCredential, user_id)
    if row:
        if browser_model and browser_model != (row.provider, row.model):
            browser_key = ""
        if browser_key and browser_key[-4:] != row.last_four:
            browser_key = ""
        return AccountLlm(row, browser_key) if row.ciphertext or browser_key else None
    if browser_key and browser_model:
        provider, model = browser_model
        transient = GroqCredential(user_id=user_id, provider=provider, model=model,
                                   storage="browser", last_four=browser_key[-4:],
                                   ciphertext=b"", verified=False)
        return AccountLlm(transient, browser_key)
    return None


def is_account_model(model: str) -> bool:
    prefix, sep, _ = model.partition("/")
    return bool(sep and (prefix in PROVIDERS or prefix == "custom"))
