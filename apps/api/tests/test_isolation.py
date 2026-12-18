"""Isolasi antar pengguna: semua endpoint ber-id milik orang lain = 404."""

from tests.conftest import make_user, upload_meeting


def test_user_cannot_access_other_users_data():
    a_client, _a = make_user()
    b_client, _b = make_user()
    meeting_id, _ = upload_meeting(a_client)
    doc = a_client.post(
        "/api/v1/documents/note",
        json={"title": "Rahasia", "text": "Dokumen rahasia milik A tentang proyek X."},
    ).json()
    ask = a_client.post(
        f"/api/v1/meetings/{meeting_id}/ask",
        json={"question": "Kapan deadline proyek?", "use_kb": True, "mode": "post"},
    )
    assert ask.status_code == 200
    qa_id = None
    for line in ask.text.splitlines():
        if '"qa_id"' in line:
            import json

            qa_id = json.loads(line[5:])["qa_id"]
    assert qa_id is not None
    token = a_client.post("/api/v1/api-tokens", json={"name": "ext"}).json()

    checks = [
        ("GET", f"/api/v1/meetings/{meeting_id}"),
        ("PATCH", f"/api/v1/meetings/{meeting_id}"),
        ("DELETE", f"/api/v1/meetings/{meeting_id}"),
        ("GET", f"/api/v1/meetings/{meeting_id}/transcript"),
        ("PATCH", f"/api/v1/meetings/{meeting_id}/segments/0"),
        ("GET", f"/api/v1/meetings/{meeting_id}/summary"),
        ("GET", f"/api/v1/meetings/{meeting_id}/events"),
        ("POST", f"/api/v1/meetings/{meeting_id}/ask"),
        ("POST", f"/api/v1/meetings/{meeting_id}/upload-url"),
        ("POST", f"/api/v1/meetings/{meeting_id}/complete-upload"),
        ("GET", f"/api/v1/documents/{doc['id']}"),
        ("DELETE", f"/api/v1/documents/{doc['id']}"),
        ("POST", f"/api/v1/documents/{doc['id']}/complete-upload"),
        ("POST", f"/api/v1/qa/{qa_id}/feedback"),
        ("GET", f"/api/v1/api-tokens/{token['id']}"),
        ("DELETE", f"/api/v1/api-tokens/{token['id']}"),
        ("POST", "/api/v1/live/ws-ticket"),
        ("POST", "/api/v1/consents"),
    ]
    for method, path in checks:
        body = {"title": "x", "text": "x", "question": "x", "feedback": 1,
                "filename": "x.wav", "content_type": "audio/wav", "size_bytes": 10,
                "meeting_id": meeting_id, "kind": "terms", "version": "1"}
        resp = b_client.request(method, path, json=body)
        assert resp.status_code == 404, (method, path, resp.status_code, resp.text)

    # Daftar B tidak memuat data A.
    assert b_client.get("/api/v1/meetings").json()["items"] == []
    assert b_client.get("/api/v1/documents").json()["items"] == []
    # Data A utuh.
    assert a_client.get(f"/api/v1/meetings/{meeting_id}").status_code == 200
