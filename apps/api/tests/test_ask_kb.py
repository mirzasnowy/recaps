"""Ask SSE sitasi valid + penolakan, KB note/upload, feedback."""

import io
from uuid import UUID

import docx

from app.db import SessionLocal
from app.models import TranscriptSegment
from app.services import qa
from tests.conftest import parse_sse, upload_meeting


def test_ask_meeting_sse_valid_citations(user_a):
    c, _user = user_a
    meeting_id, _ = upload_meeting(c)
    resp = c.post(
        f"/api/v1/meetings/{meeting_id}/ask",
        json={"question": "Kapan deadline proyek dan berapa budgetnya?",
              "use_kb": True, "mode": "post"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(resp.text)
    kinds = [kind for kind, _ in events]
    assert kinds[0] == "token"
    assert kinds[-2:] == ["citations", "done"]
    answer = "".join(data["t"] for kind, data in events if kind == "token")
    assert "tanggal 5 Desember" in answer
    citations = dict(events)["citations"]["items"] if False else [
        data for kind, data in events if kind == "citations"
    ][0]["items"]
    assert citations, answer
    for item in citations:
        assert item["ref"] in answer or f"[{item['ref']}]" in answer
        assert item["type"] == "transcript"
        assert item["start_ms"] is not None
    done = [data for kind, data in events if kind == "done"][0]
    assert done["qa_id"] >= 1
    assert set(done["timings_ms"]) >= {"embed", "retrieve", "llm_first_token", "total"}

    feedback = c.post(f"/api/v1/qa/{done['qa_id']}/feedback", json={"feedback": 1})
    assert feedback.status_code == 200
    assert feedback.json()["feedback"] == 1


def test_answer_keeps_revision_when_an_edit_commits_after_retrieval(user_a, monkeypatch):
    client, _ = user_a
    mid, _ = upload_meeting(client)
    path = f"/api/v1/meetings/{mid}"
    search = qa.search_transcript

    def search_then_edit(*args, **kwargs):
        hits = search(*args, **kwargs)
        edited = client.patch(path + "/segments/1", json={
            "text": "Klien bilang deadline proyek adalah tanggal 8 Desember.",
        })
        assert edited.status_code == 200
        return hits

    def ask():
        response = client.post(path + "/ask", json={"question": "Kapan deadline proyek?"})
        return dict(parse_sse(response.text))

    with monkeypatch.context() as patch:
        patch.setattr(qa, "search_transcript", search_then_edit)
        first = ask()
    second = ask()
    archive = client.get("/api/v1/me/export").json()
    saved = {row["id"]: row["citations"] for row in archive["qa_logs"]}
    for version, events, date in [(0, first, "5 Desember"), (1, second, "8 Desember")]:
        assert date in events["token"]["t"]
        citations = events["citations"]["items"]
        assert citations[0]["transcript_version"] == version
        assert saved[events["done"]["qa_id"]] == citations


def test_ask_refusal_when_no_evidence(user_a):
    c, _user = user_a
    meeting_id, _ = upload_meeting(c)
    resp = c.post(
        f"/api/v1/meetings/{meeting_id}/ask",
        json={"question": "Siapa nama kucing astronot di planet Mars?",
              "use_kb": False, "mode": "post"},
    )
    events = parse_sse(resp.text)
    answer = "".join(data["t"] for kind, data in events if kind == "token")
    assert answer.strip() == "Tidak ditemukan di rapat atau dokumenmu."
    citations = [data for kind, data in events if kind == "citations"][0]["items"]
    assert citations == []


def test_kb_note_then_ask(user_a):
    c, _user = user_a
    resp = c.post(
        "/api/v1/documents/note",
        json={
            "title": "Kebijakan pembayaran",
            "text": "Pembayaran invoice klien dilakukan dalam 14 hari setelah "
                    "invoice diterbitkan oleh tim keuangan perusahaan.",
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "indexed"
    resp = c.post(
        "/api/v1/ask",
        json={"question": "Dalam berapa hari pembayaran invoice dilakukan?",
              "use_kb": True},
    )
    events = parse_sse(resp.text)
    answer = "".join(data["t"] for kind, data in events if kind == "token")
    assert "14 hari" in answer
    citations = [data for kind, data in events if kind == "citations"][0]["items"]
    assert citations and citations[0]["type"] == "document"
    assert "transcript_version" not in citations[0]


def test_live_ask_finds_older_transcript_and_respects_meeting_kb_setting(user_a):
    client, user = user_a
    meeting = client.post("/api/v1/meetings", json={"source": "live", "use_kb": False})
    assert meeting.status_code == 201, meeting.text
    mid = meeting.json()["id"]
    with SessionLocal() as db:
        db.add_all([
            TranscriptSegment(
                user_id=UUID(user["id"]), meeting_id=UUID(mid), idx=idx,
                start_ms=idx * 1000, end_ms=(idx + 1) * 1000,
                text=(
                    "Kode persetujuan pengadaan adalah KERTAS BIRU."
                    if idx == 0 else "Pembahasan agenda internal dan jadwal istirahat. " * 4
                ),
            )
            for idx in range(65)
        ])
        db.commit()
    note = client.post("/api/v1/documents/note", json={
        "title": "Pengadaan",
        "text": "Kode persetujuan pengadaan adalah URANIUM.",
    })
    assert note.status_code == 201, note.text

    response = client.post(f"/api/v1/meetings/{mid}/ask", json={
        "question": "Apa kode persetujuan pengadaan?", "mode": "live", "use_kb": True,
    })
    assert response.status_code == 200
    events = parse_sse(response.text)
    answer = "".join(data["t"] for kind, data in events if kind == "token")
    assert "KERTAS BIRU" in answer
    assert "URANIUM" not in answer
    sources = dict(events)["citations"]["items"]
    assert any(item["type"] == "transcript" and item["start_ms"] == 0 for item in sources)
    assert not any(item["type"] == "document" for item in sources)
    assert all("transcript_version" not in item for item in sources)


def test_document_upload_txt_and_docx_and_pdf_no_text(user_a):
    c, _user = user_a
    # TXT
    data = b"Kontrak kerja sama berlaku selama dua belas bulan sejak ditandatangani."
    resp = c.post(
        "/api/v1/documents/upload-url",
        json={"filename": "kontrak.txt", "content_type": "text/plain",
              "size_bytes": len(data)},
    )
    assert resp.status_code == 200, resp.text
    doc_id, url = resp.json()["id"], resp.json()["url"]
    assert c.put(url, content=data, headers={"Content-Type": "text/plain"}).status_code == 200
    resp = c.post(f"/api/v1/documents/{doc_id}/complete-upload", json={})
    assert resp.json()["status"] == "indexed"

    # DOCX
    buffer = io.BytesIO()
    document = docx.Document()
    document.add_paragraph("Anggaran pelatihan tim adalah sepuluh juta rupiah per tahun.")
    document.save(buffer)
    data = buffer.getvalue()
    resp = c.post(
        "/api/v1/documents/upload-url",
        json={
            "filename": "anggaran.docx",
            "content_type": "application/vnd.openxmlformats-officedocument"
                            ".wordprocessingml.document",
            "size_bytes": len(data),
        },
    )
    doc_id, url = resp.json()["id"], resp.json()["url"]
    c.put(url, content=data, headers={"Content-Type": "application/octet-stream"})
    resp = c.post(f"/api/v1/documents/{doc_id}/complete-upload", json={})
    assert resp.json()["status"] == "indexed", resp.text

    # PDF tanpa lapisan teks -> no_text_layer
    from pypdf import PdfWriter

    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(buffer)
    data = buffer.getvalue()
    resp = c.post(
        "/api/v1/documents/upload-url",
        json={"filename": "pindai.pdf", "content_type": "application/pdf",
              "size_bytes": len(data)},
    )
    doc_id, url = resp.json()["id"], resp.json()["url"]
    c.put(url, content=data, headers={"Content-Type": "application/pdf"})
    resp = c.post(f"/api/v1/documents/{doc_id}/complete-upload", json={})
    assert resp.json()["status"] == "failed"
    assert c.get(f"/api/v1/documents/{doc_id}").json()["error_code"] == "no_text_layer"

    assert len(c.get("/api/v1/documents").json()["items"]) == 3
