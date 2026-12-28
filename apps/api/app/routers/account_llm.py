"""Manage one text connection per signed-in account without returning its key."""

import re
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.errors import ApiError, rate_limited
from app.models import GroqCredential, User
from app.services.llm.account import (
    AccountLlmUnavailable,
    encrypt_key,
    for_account,
    list_text_models,
    providers,
)
from app.services.state import hit_rate_limit

router = APIRouter(prefix="/api/v1/settings/llm", tags=["settings"])


class SaveConnection(BaseModel):
    provider: str = Field(min_length=1, max_length=24)
    model: str = Field(min_length=1, max_length=128)
    storage: Literal["browser", "server"] = "browser"
    key: SecretStr | None = None
    last_four: str | None = Field(default=None, min_length=4, max_length=4)


class ModelsRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=24)
    key: SecretStr | None = None


def browser_key(request: Request) -> str:
    key = request.headers.get("x-recaps-ai-key", "")
    if key and not re.fullmatch(r"[!-~]{4,512}", key):
        raise ApiError(422, "invalid_ai_key", "Kunci API tidak valid.")
    return key


def browser_model(request: Request) -> tuple[str, str] | None:
    value = request.headers.get("x-recaps-ai-model", "")
    if not value:
        return None
    provider, _, model = value.partition("/")
    if provider not in providers() or not re.fullmatch(r"[\w./:@~-]{1,128}", model):
        raise ApiError(422, "invalid_ai_model", "Penyedia atau model pilihan tidak valid.")
    return provider, model


def request_connection(db: Session, user: User, request: Request):
    return for_account(db, user.id, browser_key(request), browser_model(request))


def check_connection_rate(user: User, name: str) -> None:
    if not hit_rate_limit(f"rl:account-llm:{name}:{user.id}", 8, 60):
        raise rate_limited()


def _status(row: GroqCredential | None):
    return {
        "connection": None if row is None else {
            "provider": row.provider, "model": row.model, "storage": row.storage,
            "last_four": row.last_four, "connected": row.verified,
        },
        "providers": [
            {"id": pid, "label": name, "default_model": model}
            for pid, (name, _, model) in providers().items()
        ],
    }


@router.get("")
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _status(db.get(GroqCredential, user.id))


@router.post("/models")
def models(payload: ModelsRequest, request: Request, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    check_connection_rate(user, "models")
    if payload.provider not in providers():
        raise ApiError(422, "invalid_ai_provider", "Pilih penyedia model bahasa.")
    key = payload.key.get_secret_value().strip() if payload.key else ""
    try:
        if not key:
            saved = request_connection(db, user, request)
            if saved and saved.row.provider == payload.provider:
                key = saved._key()
            if not key:
                raise ApiError(
                    409, "ai_key_missing",
                    "Kunci koneksi ini tidak bisa dibuka. Periksa penyimpanan kunci.",
                )
        if not re.fullmatch(r"[!-~]{4,512}", key):
            raise ApiError(422, "invalid_ai_key", "Masukkan kunci untuk memuat daftar model.")
        return {"models": list_text_models(payload.provider, key, user_id=user.id)}
    except AccountLlmUnavailable as exc:
        raise ApiError(503, "account_llm_unavailable", str(exc)) from exc


@router.put("")
def save(payload: SaveConnection, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)):
    check_connection_rate(user, "save")
    model = payload.model.strip()
    if payload.provider not in providers() or not re.fullmatch(r"[\w./:@~-]{1,128}", model):
        raise ApiError(422, "invalid_ai_model", "Pilih penyedia dan masukkan nama model.")
    row = db.get(GroqCredential, user.id)
    same = row is not None and row.provider == payload.provider and row.storage == payload.storage
    ciphertext = b""
    if payload.storage == "server":
        if payload.key:
            key = payload.key.get_secret_value().strip()
            if not re.fullmatch(r"[!-~]{4,512}", key):
                raise ApiError(422, "invalid_ai_key", "Kunci API tidak valid.")
            try:
                ciphertext = encrypt_key(user.id, key)
            except AccountLlmUnavailable as exc:
                raise ApiError(503, "account_llm_unavailable", str(exc)) from exc
            last_four = key[-4:]
        elif same and row:
            ciphertext, last_four = row.ciphertext, row.last_four
        else:
            raise ApiError(422, "invalid_ai_key", "Masukkan kunci penyedia.")
    elif payload.last_four and re.fullmatch(r"[!-~]{4}", payload.last_four):
        last_four = payload.last_four
    else:
        raise ApiError(422, "invalid_ai_key", "Simpan kunci di browser terlebih dahulu.")

    row = db.merge(GroqCredential(user_id=user.id, provider=payload.provider, model=model,
                                 storage=payload.storage, last_four=last_four,
                                 ciphertext=ciphertext, verified=False))
    db.commit()
    return _status(row)


@router.delete("")
def remove(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(GroqCredential, user.id)
    if row:
        db.delete(row)
        db.commit()
    return _status(None)


@router.post("/test")
def test_connection(request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    check_connection_rate(user, "test")
    provider = request_connection(db, user, request)
    if provider is None:
        raise ApiError(409, "ai_key_missing", "Simpan satu koneksi AI terlebih dahulu.")
    try:
        result = provider.complete(
            [{"role": "user", "content": "Reply with OK."}], max_tokens=128, timeout=6,
        )
        if not result.text:
            raise AccountLlmUnavailable("Model tidak mengembalikan jawaban.")
    except AccountLlmUnavailable as exc:
        # Keep the last successful test associated with this saved model. A
        # transient failure or another browser without its key does not erase it.
        raise ApiError(503, "account_llm_unavailable", str(exc)) from exc
    provider.row.verified = True
    db.commit()
    return {**_status(provider.row), "source": provider.source,
            "reported_model": provider.reported_model}
