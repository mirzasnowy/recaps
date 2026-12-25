import os
import uuid

import pytest

from app.services import state


def test_expired_connections_never_release_the_replacement(monkeypatch):
    clock = [1.0]
    monkeypatch.setattr(state.time, "monotonic", lambda: clock[0])
    old = state.ConnectionLease("live", "owner", 2, 3, 10, "meeting")
    new = state.ConnectionLease("live", "owner", 2, 3, 10, "meeting")
    assert old.acquire()
    assert not new.acquire()
    clock[0] += 8
    assert old.acquire(renew=True)
    clock[0] += 5
    assert not new.acquire()
    clock[0] += 6
    assert new.acquire()
    assert not old.acquire(renew=True)
    old.release()
    old.release()
    assert state.live_active_count("owner") == 1
    new.release()
    assert state.live_active_count("owner") == 0


@pytest.mark.parametrize("backend", ["memory", "redis"])
def test_connection_capacity_across_users(backend, monkeypatch):
    if backend == "redis":
        url = os.getenv("RECAPS_TEST_REDIS_URL")
        if not url:
            pytest.skip("requires isolated test Redis")
        import redis

        client = redis.Redis.from_url(url)
        monkeypatch.setattr(state, "get_redis", lambda: client)
    kind = uuid.uuid4().hex
    first, second, third, fourth = [
        state.ConnectionLease(kind, owner, 1, 2, 30) for owner in ("a", "a", "b", "c")
    ]
    try:
        assert first.acquire()
        assert not second.acquire()
        assert third.acquire()
        assert not fourth.acquire()
        first.release()
        assert fourth.acquire()
        assert fourth.acquire(renew=True)
        first.release()
        assert not second.acquire()
    finally:
        for slot in (first, second, third, fourth):
            slot.release()


def test_private_meeting_rejects_live_ticket(user_a):
    client, _ = user_a
    meeting = client.post("/api/v1/meetings", json={
        "title": "local", "mode": "private", "source": "live",
    }).json()
    response = client.post("/api/v1/live/ws-ticket", json={"meeting_id": meeting["id"]})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "private_mode"
