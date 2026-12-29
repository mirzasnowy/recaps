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
_leases: dict[str, dict[str, float]] = {}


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
        _leases.clear()


# --- Rate limit ---
def record_throttle(ip: str, route: str, request_id: str) -> None:
    """Private incident buffer. Never export addresses to log aggregators."""
    from ipaddress import ip_address

    try:
        address = str(ip_address(ip))
    except ValueError:
        return
    try:
        client = get_redis()
        if client is None:
            return
        key = "audit:throttles"
        now = time.time()
        event = json.dumps({"ip": address, "route": route, "request_id": request_id})
        with client.pipeline() as pipe:
            pipe.zadd(key, {event: now})
            pipe.zremrangebyscore(key, "-inf", now - 600)
            pipe.zremrangebyrank(key, 0, -501)
            pipe.expire(key, 600)
            pipe.execute()
    except Exception:
        log.warning("throttle_audit_unavailable")


def hit_rate_limit(key: str, limit: int, window_sec: int) -> bool:
    """True bila masih di bawah batas (request boleh jalan)."""
    client = get_redis()
    if client is not None:
        try:
            value, _ = client.pipeline().incr(key).expire(key, window_sec, nx=True).execute()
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
    _require_dev_fallback()
    with _lock:
        item = _tickets.pop(digest, None)
    if item is None or item[1] <= time.time():
        return None
    return json.loads(item[0])


# Each connection owns a unique member. Renewing a different connection cannot
# extend a dead member's lifetime. All checks and writes run in one Redis script.
_LEASE = """
local now = tonumber(redis.call('TIME')[1])
for i,key in ipairs(KEYS) do
    redis.call('ZREMRANGEBYSCORE', key, '-inf', now)
    if ARGV[3] == 'renew' then
        if not redis.call('ZSCORE', key, ARGV[1]) then return 0 end
    elseif redis.call('ZCARD', key) >= tonumber(ARGV[3+i]) then
        return 0
    end
end
for _,key in ipairs(KEYS) do
    redis.call('ZADD', key, now + tonumber(ARGV[2]), ARGV[1])
    redis.call('EXPIRE', key, tonumber(ARGV[2]) + 1)
end
return 1
"""


class ConnectionLease:
    def __init__(self, kind: str, user_id: str, per_user: int, total: int,
                 ttl: int, resource: str | None = None):
        prefix = f"slots:{kind}"
        self.keys = [f"{prefix}:user:{user_id}", f"{prefix}:all"]
        self.limits = [per_user, total]
        if resource:
            self.keys.append(f"{prefix}:resource:{resource}")
            self.limits.append(1)
        self.member = secrets.token_hex(16)
        self.ttl = ttl

    def acquire(self, *, renew: bool = False) -> bool:
        client = get_redis()
        if client is not None:
            try:
                return bool(client.eval(
                    _LEASE, len(self.keys), *self.keys, self.member, self.ttl,
                    "renew" if renew else "new", *self.limits,
                ))
            except Exception:
                log.warning("redis_lease_unavailable")
                return False
        if not get_settings().is_dev:
            return False
        now = time.monotonic()
        with _lock:
            for key, limit in zip(self.keys, self.limits, strict=True):
                members = _leases.setdefault(key, {})
                for member, until in list(members.items()):
                    if until <= now:
                        del members[member]
                if renew and self.member not in members:
                    return False
                if not renew and len(members) >= limit:
                    return False
            for key in self.keys:
                _leases[key][self.member] = now + self.ttl
        return True

    def release(self) -> None:
        client = get_redis()
        if client is not None:
            try:
                with client.pipeline() as pipe:
                    for key in self.keys:
                        pipe.zrem(key, self.member)
                    pipe.execute()
            except Exception:
                log.warning("redis_lease_release_failed")
            return
        with _lock:
            for key in self.keys:
                members = _leases.get(key)
                if members is not None:
                    members.pop(self.member, None)
                    if not members:
                        del _leases[key]


def live_active_count(user_id: str) -> int:
    key = f"slots:live:user:{user_id}"
    client = get_redis()
    if client is not None:
        try:
            return int(client.zcount(key, f"({client.time()[0]}", "+inf"))
        except Exception:
            log.warning("redis_live_count_failed")
    _require_dev_fallback()
    with _lock:
        now = time.monotonic()
        return sum(until > now for until in _leases.get(key, {}).values())
