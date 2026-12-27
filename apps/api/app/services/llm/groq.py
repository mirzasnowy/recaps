"""Account-owned Groq connection. Provider failure never selects another model."""

import uuid

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import GroqCredential
from app.services.llm.base import LlmResult, LlmUnavailable

GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqUnavailable(LlmUnavailable):
    pass


def credential_cipher() -> Fernet:
    try:
        return Fernet(get_settings().byok_encryption_key.get_secret_value())
    except (ValueError, TypeError) as exc:
        raise GroqUnavailable("Penyimpanan kunci Groq belum siap.") from exc


def encrypt_key(user_id: uuid.UUID, key: str) -> bytes:
    return credential_cipher().encrypt(user_id.bytes + key.encode())


class GroqClient:
    name = "groq"

    def __init__(self, row: GroqCredential):
        self.row = row

    def complete(self, messages, *, model=GROQ_MODEL, max_tokens, temperature=0.2) -> LlmResult:
        try:
            data = credential_cipher().decrypt(self.row.ciphertext)
            if not data.startswith(self.row.user_id.bytes):
                raise InvalidToken()
            key = data[16:].decode()
        except (InvalidToken, UnicodeError) as exc:
            raise GroqUnavailable(
                "Kunci Groq tidak dapat dibuka. Ganti kunci di Pengaturan."
            ) from exc
        try:
            with httpx.Client(timeout=httpx.Timeout(45, connect=5), trust_env=False) as client:
                response = client.post(
                    GROQ_URL,
                    headers={"Authorization": f"Bearer {key}"},
                    json={"model": model, "messages": messages, "max_completion_tokens": max_tokens,
                          "temperature": temperature},
                )
            if response.status_code in (401, 403):
                raise GroqUnavailable("Kunci Groq ditolak. Cek atau ganti kunci di Pengaturan.")
            if response.status_code == 429:
                raise GroqUnavailable("Batas pemakaian Groq tercapai. Coba lagi nanti.")
            response.raise_for_status()
            payload = response.json()
            usage = payload["usage"]
            result = payload["choices"][0]["message"]["content"]
            if not isinstance(result, str) or not result.strip():
                raise ValueError("Missing completion")
            return LlmResult(
                text=result, model=f"groq/{model}",
                input_tokens=int(usage["prompt_tokens"]),
                output_tokens=int(usage["completion_tokens"]),
            )
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
            raise GroqUnavailable(
                "Groq gagal menjawab. Tes koneksi di Pengaturan lalu coba lagi."
            ) from exc


def for_account(db: Session, user_id: uuid.UUID) -> GroqClient | None:
    row = db.get(GroqCredential, user_id)
    return GroqClient(row) if row is not None else None
