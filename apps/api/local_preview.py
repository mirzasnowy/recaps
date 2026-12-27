"""Loopback-only Community preview. Never imported by the deployed ASGI apps."""

import argparse
import json
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import uvicorn
from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "preview"
MODEL = ROOT / "models" / "whisper-base"
ORIGIN = "http://127.0.0.1:3210"


def configure(api_port: int = 8000, origin: str = ORIGIN):
    data = DATA if api_port == 8000 else DATA.with_name(f"preview-{api_port}")
    data.mkdir(parents=True, exist_ok=True)
    sys.path.append(str(ROOT / "models" / "preview-runtime"))
    os.environ.update(
        APP_ENV="local",
        DATABASE_URL=f"sqlite:///{(data / 'community.sqlite3').as_posix()}",
        REDIS_URL="",
        QUEUE_MODE="inline",
        S3_ENDPOINT="local",
        SESSION_COOKIE_NAME="recaps_preview_session",
        SESSION_TTL_DAYS="1",
        LOCAL_STORAGE_DIR=str(data / "storage"),
        STORAGE_SIGNING_SECRET=secrets.token_urlsafe(),
        PUBLIC_WEB_ORIGIN=origin,
        PUBLIC_API_ORIGIN=f"http://127.0.0.1:{api_port}",
        PUBLIC_WS_URL=f"ws://127.0.0.1:{api_port}/ws/live",
        EXTENSION_ORIGIN="",
        SMTP_HOST="",
        GOOGLE_CLIENT_ID="",
        GOOGLE_CLIENT_SECRET="",
        EXPOSE_DEV_TOKENS="false",
        STRIPE_SECRET_KEY="",
        STRIPE_WEBHOOK_SECRET="",
        STRIPE_PRICE_PLUS="",
        SENTRY_DSN="",
        LLM_API_KEY="",
        LLM_PROVIDER="",
        EMBED_MODEL_DIR="",
        SILERO_VAD_MODEL="",
        ASR_ENGINE="faster_whisper" if (MODEL / "model.bin").is_file() else "fake",
        ASR_MODEL=str(MODEL),
        PRICES_PATH=str(ROOT / "prices.yaml"),
        HF_HUB_OFFLINE="1",
    )


SAMPLES = (
    (
        "Proposal klien",
        "live",
        "Jumat",
        "Kita sepakat mengirim proposal senilai Rp45 juta termasuk desain dan produksi.",
        "Kirim proposal ke klien",
        "Lila",
        "Batas anggaran klien Rp50 juta. Revisi termasuk dua putaran.",
    ),
    (
        "Wawancara pengguna",
        "upload",
        "Selasa",
        "Pengguna ingin menandai keputusan tanpa membuka ulang rekaman.",
        "Siapkan prototipe penanda keputusan",
        "Bima",
        "Uji prototipe bersama tiga pengguna baru.",
    ),
    (
        "Persiapan peluncuran",
        "live",
        "Rabu",
        "Tim sepakat memulai uji coba bersama dua belas peserta.",
        "Kirim undangan uji coba",
        "Mira",
        "Minta umpan balik setelah sesi pertama.",
    ),
)


def run(api_port: int = 8000, web_port: int = 3210):
    origin = f"http://127.0.0.1:{web_port}"
    configure(api_port, origin)
    from app.db import get_db, get_engine
    from app.deps import authenticate, user_out
    from app.errors import ApiError, rate_limited
    from app.jobs.common import rebuild_chunks_from_segments
    from app.main import app
    from app.models import (
        Base,
        DocChunk,
        Document,
        Meeting,
        Summary,
        TranscriptSegment,
        UsageEvent,
        User,
    )
    from app.routers.auth import create_session
    from app.services.embed import get_embedder
    from app.services.state import hit_rate_limit
    from app.stream import ws_live

    sample_path = ROOT.parent / "web" / "src" / "lib" / "proposal.json"
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    Base.metadata.create_all(get_engine())
    app.state.preview = True
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    app.add_api_websocket_route("/ws/live", ws_live)

    @app.post("/api/v1/preview/session")
    def start(request: Request, response: Response, db: Session = Depends(get_db)):
        if request.headers.get("origin") != origin:
            raise ApiError(403, "forbidden_origin", "Buka pratinjau dari komputer ini.")
        active = authenticate(db, request)
        if active and active.email.endswith("@recaps.invalid"):
            return {"user": user_out(active)}
        if active:
            raise ApiError(409, "session_active", "Keluar dahulu untuk membuka ruang contoh.")
        if not hit_rate_limit("preview", 30, 3600):
            raise rate_limited()
        now = datetime.now(UTC)
        user = User(email=f"contoh-{secrets.token_hex(4)}@recaps.invalid")
        db.add(user)
        db.flush()
        for n, (title, source, due, decision, task, owner, note) in enumerate(SAMPLES):
            duration = (810, 1510, 500)[n]
            meeting = Meeting(
                title=title,
                user_id=user.id,
                source=source,
                language="id",
                status="done",
                created_at=now - timedelta(days=n),
                duration_sec=duration,
            )
            db.add(meeting)
            db.flush()
            parts = [
                ("Mira", f"Apa keputusan kita untuk {title.lower()}?"),
                ("Bima", decision),
                ("Oka", note),
                (owner, f"{task} hari {due}. Saya yang bertanggung jawab."),
            ]
            if n == 0:
                parts = list(zip(sample["speakers"], sample["lines"], strict=True))
            for idx, (speaker, text) in enumerate(parts):
                start_ms = sample["times"][idx] * 1000 if n == 0 else idx * 15000
                db.add(
                    TranscriptSegment(
                        meeting_id=meeting.id,
                        user_id=user.id,
                        idx=idx,
                        speaker=speaker,
                        text=text,
                        start_ms=start_ms,
                        end_ms=start_ms + 3000,
                    )
                )
            db.flush()
            rebuild_chunks_from_segments(db, meeting)
            db.add(
                Summary(
                    meeting_id=meeting.id,
                    user_id=user.id,
                    model="sample",
                    prompt_version="sample",
                    summary_md=sample["summary"]
                    if n == 0
                    else f"## Keputusan\n{decision}\n\n## Catatan\n{note}",
                    action_items=sample["tasks"]
                    if n == 0
                    else [dict(task=task, owner=owner, due=due, ref_start_ms=45000)],
                )
            )
            db.add(
                UsageEvent(
                    user_id=user.id,
                    meeting_id=meeting.id,
                    kind="asr_seconds",
                    amount=duration,
                    cost_usd=0,
                )
            )
        text = sample["quote"]
        doc = Document(
            filename=sample["filename"],
            user_id=user.id,
            status="indexed",
            bytes=len(text.encode()),
        )
        db.add(doc)
        db.flush()
        db.add(
            DocChunk(
                document_id=doc.id,
                user_id=user.id,
                chunk_index=0,
                text=text,
                page=sample["page"],
                embedding=get_embedder().embed_passages([text])[0],
            )
        )
        create_session(db, user, response)
        return {"user": user_out(user)}

    # Never log storage signatures or WebSocket ticket URLs.
    uvicorn.run(app, host="127.0.0.1", port=api_port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--web-port", type=int, default=3210)
    args = parser.parse_args()
    if not all(1024 <= port <= 65535 for port in (args.api_port, args.web_port)):
        parser.error("Use ports between 1024 and 65535")
    if args.api_port == args.web_port:
        parser.error("Use different ports for API and web")
    run(args.api_port, args.web_port)
