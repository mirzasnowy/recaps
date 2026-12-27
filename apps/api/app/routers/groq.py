"""Authenticated Groq connection management. Responses contain metadata only."""

import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel, SecretStr
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.errors import ApiError, rate_limited
from app.models import GroqCredential, User
from app.services.llm.groq import GROQ_MODEL, GroqClient, GroqUnavailable, encrypt_key
from app.services.state import hit_rate_limit

router = APIRouter(prefix="/api/v1/settings/groq", tags=["settings"])


class GroqKeyIn(BaseModel):
    key: SecretStr


def _status(row: GroqCredential | None) -> dict:
    return {"saved": row is not None, "connected": bool(row and row.verified),
            "last_four": row.last_four if row else None, "model": GROQ_MODEL}


@router.get("")
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _status(db.get(GroqCredential, user.id))


@router.put("")
def save(payload: GroqKeyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = payload.key.get_secret_value().strip()
    if not re.fullmatch(r"gsk_[A-Za-z0-9_\-]{16,200}", key):
        raise ApiError(422, "invalid_groq_key", "Kunci Groq tidak valid.")
    try:
        row = db.merge(GroqCredential(user_id=user.id, ciphertext=encrypt_key(user.id, key),
                                      last_four=key[-4:], verified=False))
    except GroqUnavailable as exc:
        raise ApiError(503, "groq_unavailable", str(exc)) from exc
    db.commit()
    return _status(row)


@router.delete("")
def remove(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(GroqCredential, user.id)
    if row is not None:
        db.delete(row)
        db.commit()
    return _status(None)


@router.post("/test")
def test_connection(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not hit_rate_limit(f"rl:groq-test:{user.id}", 5, 600):
        raise rate_limited()
    row = db.get(GroqCredential, user.id)
    if not row:
        raise ApiError(409, "groq_key_missing", "Simpan kunci Groq terlebih dahulu.")
    try:
        GroqClient(row).complete([{"role": "user", "content": "Reply OK."}], max_tokens=8)
    except GroqUnavailable as exc:
        row.verified = False
        db.commit()
        raise ApiError(503, "groq_unavailable", str(exc)) from exc
    row.verified = True
    db.commit()
    return _status(row)
