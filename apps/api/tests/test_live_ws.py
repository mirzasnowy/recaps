"""Live WebSocket: tiket sekali pakai, frame PCM, final, stop -> finalize."""

import math
import struct

from tests.conftest import make_user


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
