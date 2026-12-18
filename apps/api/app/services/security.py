"""Password argon2id dan token acak yang disimpan sebagai hash SHA-256."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(raw: str) -> bytes:
    return hashlib.sha256(raw.encode()).digest()
