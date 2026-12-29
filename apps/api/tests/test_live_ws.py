"""Live WebSocket: tiket sekali pakai, frame PCM, final, stop -> finalize."""

import math
import struct
from itertools import count
from types import SimpleNamespace

from app import stream
from app.services import qa
from tests.conftest import make_user, parse_sse


def _pcm_frame(amplitude=10000, samples=1600):
    return struct.pack(
        f"<{samples}h",
        *[int(amplitude * math.sin(2 * math.pi * 440 * i / 16000))
          for i in range(samples)],
    )


def test_live_ws_flow(user_a, stream_client):
    c, _user = user_a
    meeting_id = c.post(
        "/api/v1/meetings",
        json={"title": "Live uji", "source": "live", "language": "id"},
    ).json()["id"]
    request = {"meeting_id": meeting_id}
    refused = c.post("/api/v1/live/ws-ticket", json=request)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "recording_consent_required"
    consent = c.post("/api/v1/consents", json={
        **request, "kind": "recording_notice", "version": "1",
    })
    assert consent.status_code == 201, consent.text
    ticket_resp = c.post("/api/v1/live/ws-ticket", json={"meeting_id": meeting_id})
    assert ticket_resp.status_code == 200, ticket_resp.text
    ticket = ticket_resp.json()["ticket"]

    with stream_client.websocket_connect(f"/ws/live?ticket={ticket}") as ws:
        ws.send_json({
            "type": "start", "meeting_id": meeting_id, "language": "id",
            "sample_rate": 16000, "encoding": "pcm_s16le", "channels": 1,
        })
        assert ws.receive_json() == {"type": "ready"}
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
        for _ in range(10):  # 1 detik suara
            ws.send_bytes(_pcm_frame())
        for _ in range(10):  # 1 detik diam -> utterance selesai
            ws.send_bytes(_pcm_frame(amplitude=0))
        final = ws.receive_json()
        assert final["type"] == "final", final
        assert final["idx"] == 0
        assert final["text"]
        ws.send_json({"type": "stop"})
        closed = ws.receive_json()
        assert closed == {"type": "closed", "reason": "stop"}

    # Tiket sekali pakai: pemakaian kedua ditolak 4401.
    from starlette.websockets import WebSocketDisconnect

    try:
        with stream_client.websocket_connect(f"/ws/live?ticket={ticket}") as ws:
            ws.receive_json()
        raise AssertionError("tiket bekas seharusnya ditolak")
    except WebSocketDisconnect as exc:
        assert exc.code == 4401

    detail = c.get(f"/api/v1/meetings/{meeting_id}").json()
    assert detail["status"] == "done", detail
    transcript = c.get(f"/api/v1/meetings/{meeting_id}/transcript").json()
    assert len(transcript["segments"]) >= 1
    summary = c.get(f"/api/v1/meetings/{meeting_id}/summary")
    assert summary.status_code == 200


def test_live_ws_ticket_other_user_404():
    a_client, _a = make_user()
    b_client, _b = make_user()
    meeting_id = a_client.post(
        "/api/v1/meetings", json={"title": "Live", "source": "live"}
    ).json()["id"]
    resp = b_client.post("/api/v1/live/ws-ticket", json={"meeting_id": meeting_id})
    assert resp.status_code == 404


def test_live_disconnect_persists_tail_without_notifying_closed_socket(
    user_a, stream_client, monkeypatch
):
    from starlette.websockets import WebSocket

    client, _ = user_a
    text = "Ucapan terakhir tersimpan."
    monkeypatch.setattr(stream, "_transcribe_utterance", lambda *_: text)
    sent_types = []
    send_json = WebSocket.send_json

    async def record_message(self, data, mode="text"):
        sent_types.append(data["type"])
        await send_json(self, data, mode=mode)

    monkeypatch.setattr(WebSocket, "send_json", record_message)
    meeting = client.post(
        "/api/v1/meetings", json={"title": "Putus saat berbicara", "source": "live"}
    ).json()["id"]
    request = {"meeting_id": meeting}
    assert client.post(
        "/api/v1/consents", json={**request, "kind": "recording_notice", "version": "1"}
    ).status_code == 201
    ticket = client.post("/api/v1/live/ws-ticket", json=request).json()["ticket"]
    with stream_client.websocket_connect(f"/ws/live?ticket={ticket}") as ws:
        ws.send_json({"type": "start", **request})
        assert ws.receive_json() == {"type": "ready"}
        for _ in range(10):
            ws.send_bytes(_pcm_frame())
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}

    assert sent_types == ["ready", "pong"]
    transcript = client.get(f"/api/v1/meetings/{meeting}/transcript").json()
    assert [segment["text"] for segment in transcript["segments"]] == [text]
    assert client.get(f"/api/v1/meetings/{meeting}").json()["status"] == "done"


def test_live_decision_uses_transcript_and_owned_kb_before_stop(
    user_a, user_b, stream_client, monkeypatch
):
    client, _ = user_a
    other_client, _ = user_b
    note = client.post("/api/v1/documents/note", json={
        "title": "Kebijakan diskon",
        "text": "Diskon tahunan maksimal 15 persen. Diskon lebih tinggi perlu persetujuan.",
    })
    assert note.status_code == 201, note.text
    foreign = other_client.post("/api/v1/documents/note", json={
        "title": "Kebijakan diskon akun lain",
        "text": "Diskon tahunan maksimal 90 persen.",
    })
    assert foreign.status_code == 201, foreign.text

    embedder = qa.get_embedder()

    def embed_query(query):
        assert query.startswith("Sebaiknya saya jawab apa?")
        assert "Klien meminta diskon tahunan 25 persen." in query
        return embedder.embed_query(query)

    monkeypatch.setattr(qa, "get_embedder", lambda: SimpleNamespace(embed_query=embed_query))

    def capture_answer(messages, **_):
        assert "satu tindakan atau kalimat siap ucap" in messages[0]["content"]
        context = messages[1]["content"]
        assert "[L1]" in context and "Klien meminta diskon tahunan 25 persen." in context
        assert "[K1]" in context and "maksimal 15 persen" in context
        assert "maksimal 90 persen" not in context
        yield "Tawarkan 15 persen tanpa persetujuan tambahan. [K"
        yield "1] Klien meminta 25 persen. [L1] [K99]"

    monkeypatch.setattr(qa, "get_llm_client", lambda: SimpleNamespace(stream=capture_answer))
    monkeypatch.setattr(
        stream, "_transcribe_utterance", lambda *_: "Klien meminta diskon tahunan 25 persen."
    )
    # Kirim 32 detik hening tanpa menunggu waktu nyata.
    ticks = count(step=0.1)
    monkeypatch.setattr(stream, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    meeting = client.post("/api/v1/meetings", json={
        "title": "Negosiasi", "source": "live", "use_kb": True,
    })
    assert meeting.status_code == 201, meeting.text
    mid = meeting.json()["id"]
    consent = client.post("/api/v1/consents", json={
        "meeting_id": mid, "kind": "recording_notice", "version": "1",
    })
    assert consent.status_code == 201, consent.text
    ticket = client.post("/api/v1/live/ws-ticket", json={"meeting_id": mid}).json()["ticket"]
    with stream_client.websocket_connect(f"/ws/live?ticket={ticket}") as ws:
        ws.send_json({"type": "start", "meeting_id": mid})
        assert ws.receive_json() == {"type": "ready"}
        silent_frame = _pcm_frame(amplitude=0)
        for _ in range(320):
            ws.send_bytes(silent_frame)
        for _ in range(10):
            ws.send_bytes(_pcm_frame())
        for _ in range(10):
            ws.send_bytes(silent_frame)
        segment = ws.receive_json()
        assert segment["type"] == "final", segment
        assert segment["start_ms"] >= 31_950

        response = client.post(f"/api/v1/meetings/{mid}/ask", json={
            "question": "Sebaiknya saya jawab apa?", "mode": "live", "use_kb": True,
        })
        assert response.status_code == 200
        events = parse_sse(response.text)
        answer = "".join(value["t"] for event, value in events if event == "token")
        assert "[K1]" in answer and "[L1]" in answer and "[K99]" not in answer
        assert [event for event, _ in events][-2:] == ["citations", "done"]
        citations = dict(events)["citations"]["items"]
        assert citations[0]["document_id"] == note.json()["id"]
        assert citations[1]["start_ms"] == segment["start_ms"]
        assert client.get(f"/api/v1/meetings/{mid}").json()["status"] == "processing"

        ws.send_json({"type": "stop"})
        assert ws.receive_json() == {"type": "closed", "reason": "stop"}
