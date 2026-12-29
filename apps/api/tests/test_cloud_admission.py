from app.config import get_settings


def test_upload_admission_caps_account_and_keeps_other_routes_available(user_a, user_b, monkeypatch):
    from types import SimpleNamespace

    from app.services import state

    first, _ = user_a
    second, _ = user_b
    route = "/api/v1/meetings"
    body = {"title": "Admission fixture", "source": "upload"}
    for _ in range(15):
        assert first.post(route, json=body).status_code == 201
    rejected = first.post(route, json=body)
    assert rejected.status_code == 429
    assert rejected.json()["error"]["code"] == "rate_limited"
    assert second.post(route, json=body).status_code == 201
    assert first.get(route).status_code == 200
    later = state.time.time() + 61
    monkeypatch.setattr(state, "time", SimpleNamespace(time=lambda: later))
    assert first.post(route, json=body).status_code == 201


def test_emergency_switches_block_new_cloud_work_and_recover(user_a, monkeypatch):
    client, _ = user_a
    settings = get_settings()
    route = "/api/v1/meetings"
    ask = "/api/v1/ask"
    body = {"title": "Recovery fixture", "source": "upload"}
    document = {"title": "Referensi", "text": "Catatan uji pemulihan."}
    with monkeypatch.context() as patch:
        patch.setattr(settings, "cloud_ingest_enabled", False)
        patch.setattr(settings, "cloud_live_enabled", False)
        patch.setattr(settings, "cloud_ask_enabled", False)
        results = (
            (client.post(route, json=body), "ingest_paused"),
            (client.post("/api/v1/documents/note", json=document), "ingest_paused"),
            (client.post(route, json={**body, "source": "live"}), "live_paused"),
            (client.post(ask, json={"question": "Apa statusnya?"}), "ask_paused"),
        )
        for response, code in results:
            assert response.status_code == 503
            assert response.json()["error"]["code"] == code
        assert client.get(route).status_code == 200
        assert client.get("/healthz").status_code == 200
    assert client.post(route, json=body).status_code == 201
    assert client.post(route, json={**body, "source": "live"}).status_code == 201
    assert client.post("/api/v1/documents/note", json=document).status_code == 201
    assert client.post(ask, json={"question": "Apa isi catatan uji?"}).status_code == 200


def test_backlog_sheds_new_work_and_recovers(user_a, monkeypatch):
    from types import SimpleNamespace

    import rq

    from app.services import queue

    client, _ = user_a
    backlog = SimpleNamespace(count=6)
    monkeypatch.setattr(get_settings(), "queue_mode", "rq")
    monkeypatch.setattr(queue, "get_redis", lambda: object())
    monkeypatch.setattr(rq, "Queue", lambda *args, **kwargs: backlog)
    route = "/api/v1/meetings"
    for source in ("upload", "live"):
        response = client.post(route, json={"source": source})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "server_busy"
    assert client.get(route).status_code == 200
    assert client.get("/healthz").status_code == 200
    backlog.count = 5
    assert client.post(route, json={"source": "upload"}).status_code == 201
