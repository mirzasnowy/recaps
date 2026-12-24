"""State bersama: Redis bila tersedia, fallback in-memory bila tidak.

Dipakai untuk rate limit, tiket WebSocket sekali pakai, dan hitungan sesi
live. Di produksi Redis wajib ada (API dan stream proses terpisah); fallback
in-memory hanya untuk dev/tes satu proses. Lihat ADR di README.
"""

import hashlib
import json
import secrets
import threading
import time

from app.config import get_settings
from app.errors import ApiError
from app.observability import get_logger

log = get_logger("recaps.state")

_redis_client = None
_redis_checked = False
_lock = threading.Lock()
_counters: dict[str, tuple[int, float]] = {}  # key -> (nilai, kedaluwarsa epoch)
_tickets: dict[str, tuple[str, float]] = {}  # hash -> (json, kedaluwarsa epoch)
_live_counts: dict[str, int] = {}


def get_redis():
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    url = get_settings().redis_url
    if not url:
        return None
    try:
        import redis

        client = redis.Redis.from_url(
            url, socket_connect_timeout=2, socket_timeout=2, decode_responses=True
        )
        client.ping()
        _redis_client = client
        _redis_checked = True
    except Exception:
        log.warning("redis_unavailable")
        # A temporary startup outage must not disable shared state until restart.
        return None
    return _redis_client


def _require_dev_fallback() -> None:
    if not get_settings().is_dev:
        raise ApiError(503, "server_busy", "Layanan belum terhubung. Coba lagi sebentar.")


def redis_ready() -> bool:
    try:
        client = get_redis()
        return client is not None and bool(client.ping())
    except Exception:
        return False


def reset_state_for_tests() -> None:
    with _lock:
        _counters.clear()
        _tickets.clear()
        _live_counts.clear()


# --- Rate limit ---
def hit_rate_limit(key: str, limit: int, window_sec: int) -> bool:
    """True bila masih di bawah batas (request boleh jalan)."""
    client = get_redis()
    if client is not None:
        try:
            value = client.incr(key)
            if value == 1:
                client.expire(key, window_sec)
            return value <= limit
        except Exception:
            log.warning("redis_rate_limit_failed")
    _require_dev_fallback()
    now = time.time()
    with _lock:
        value, expires = _counters.get(key, (0, now + window_sec))
        if expires <= now:
            value, expires = 0, now + window_sec
        value += 1
        _counters[key] = (value, expires)
        return value <= limit


def peek_rate_limit(key: str) -> int:
    client = get_redis()
    if client is not None:
        try:
            return int(client.get(key) or 0)
        except Exception:
            pass
    _require_dev_fallback()
    with _lock:
        value, expires = _counters.get(key, (0, 0))
        return value if expires > time.time() else 0


def clear_rate_limit(key: str) -> None:
    client = get_redis()
    if client is not None:
        try:
            client.delete(key)
            return
        except Exception:
            pass
    with _lock:
        _counters.pop(key, None)


# --- Tiket WebSocket sekali pakai ---
def create_ws_ticket(user_id: str, meeting_id: str, ttl_sec: int = 30) -> str:
    raw = secrets.token_urlsafe(32)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    payload = json.dumps({"user_id": user_id, "meeting_id": meeting_id})
    client = get_redis()
    if client is not None:
        client.setex(f"ws:ticket:{digest}", ttl_sec, payload)
    else:
        _require_dev_fallback()
        with _lock:
            _tickets[digest] = (payload, time.time() + ttl_sec)
    return raw


def consume_ws_ticket(raw: str) -> dict | None:
    if not raw:
        return None
    digest = hashlib.sha256(raw.encode()).hexdigest()
    client = get_redis()
    if client is not None:
        try:
            payload = client.getdel(f"ws:ticket:{digest}")
        except Exception:
            payload = None
        return json.loads(payload) if payload else None
    with _lock:
        item = _tickets.pop(digest, None)
    if item is None or item[1] <= time.time():
        return None
    return json.loads(item[0])


# --- Sesi live serentak ---
def live_acquire(user_id: str, per_user_limit: int, global_limit: int) -> str | None:
    """Kembalikan None bila berhasil, atau kode error bila penuh."""
    client = get_redis()
    if client is not None:
        try:
            user_key = f"live:active:{user_id}"
            user_count = client.incr(user_key)
            client.expire(user_key, 4 * 3600)
            global_count = client.incr("live:active:global")
            client.expire("live:active:global", 4 * 3600)
            if user_count > per_user_limit or global_count > global_limit:
                client.decr(user_key)
                client.decr("live:active:global")
                return "server_busy"
            return None
        except Exception:
            log.warning("redis_live_count_failed")
    if not get_settings().is_dev:
        return "server_busy"
    with _lock:
        total = sum(_live_counts.values())
        mine = _live_counts.get(user_id, 0)
        if mine >= per_user_limit or total >= global_limit:
            return "server_busy"
        _live_counts[user_id] = mine + 1
        return None


def live_release(user_id: str) -> None:
    client = get_redis()
    if client is not None:
        try:
            for key in (f"live:active:{user_id}", "live:active:global"):
                value = client.decr(key)
                if value < 0:
                    client.set(key, 0, ex=4 * 3600)
            return
        except Exception:
            pass
    with _lock:
        mine = _live_counts.get(user_id, 0)
        if mine <= 1:
            _live_counts.pop(user_id, None)
        else:
            _live_counts[user_id] = mine - 1


def live_active_count(user_id: str) -> int:
    client = get_redis()
    if client is not None:
        try:
            return int(client.get(f"live:active:{user_id}") or 0)
        except Exception:
            pass
    with _lock:
        return _live_counts.get(user_id, 0)
