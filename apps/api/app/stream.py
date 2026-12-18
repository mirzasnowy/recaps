"""Stream service WebSocket /ws/live (uvicorn app.stream:app), Bagian 10.

Pseudo-streaming Strategi B: VAD (Silero ONNX/energy) -> utterance ->
ASR engine. Tiket sekali pakai, origin check, batas pesan 64KB, rate audio,
buffer cap 30 dtk, warning asr_lagging, final disimpan bertahap, job
finalize saat stop/putus, heartbeat 60 dtk, MAX_LIVE_SESSIONS + batas plan.
"""

import asyncio
import json
import tempfile
import time
import uuid
import wave
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.models import Meeting, TranscriptSegment, UsageEvent, User
from app.observability import (
    configure_logging,
    get_logger,
    live_final_latency,
    live_sessions_active,
)
from app.plans import plan_for
from app.services import quota
from app.services.asr.base import language_for
from app.services.asr.engines import get_asr_engine
from app.services.asr.vad import UtteranceSegmenter
from app.services.queue import enqueue
from app.services.state import consume_ws_ticket, live_acquire, live_release

configure_logging()
log = get_logger("recaps.stream")

app = FastAPI(title="Recaps Stream", version="0.1.0")

MAX_MESSAGE_BYTES = 64 * 1024
BUFFER_CAP_MS = 30_000


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


def _write_wav(pcm: bytes, path: str) -> None:
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm)


def _transcribe_utterance(pcm: bytes, language: str) -> str:
    engine = get_asr_engine()
    with tempfile.TemporaryDirectory(prefix="recaps-live-") as workdir:
        wav_path = str(Path(workdir) / "utterance.wav")
        _write_wav(pcm, wav_path)
        segments = engine.transcribe(wav_path, language_for(language))
    return " ".join(s.text.strip() for s in segments if s.text.strip()).strip()


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket):
    settings = get_settings()
    await websocket.accept()

    ticket = websocket.query_params.get("ticket", "")
    payload = consume_ws_ticket(ticket)
    if payload is None:
        await websocket.close(code=4401)
        return
    origin = websocket.headers.get("origin")
    if origin and origin not in settings.allowed_origins:
        await websocket.close(code=4403)
        return

    user_id = uuid.UUID(payload["user_id"])
    meeting_id = uuid.UUID(payload["meeting_id"])
    with SessionLocal() as db:
        user = db.get(User, user_id)
        meeting = db.execute(
            select(Meeting).where(
                Meeting.id == meeting_id, Meeting.user_id == user_id
            )
        ).scalar_one_or_none()
        if user is None or meeting is None or meeting.source != "live":
            await websocket.close(code=4404)
            return
        plan = plan_for(user.plan)
        minutes_left = plan["minutes_per_month"] - quota.minutes_used(db, user_id)
        if minutes_left <= 0:
            await websocket.send_json({"type": "error", "code": "quota_exceeded"})
            await websocket.close(code=4429)
            return
        next_idx = db.execute(
            select(func.coalesce(func.max(TranscriptSegment.idx), -1)).where(
                TranscriptSegment.meeting_id == meeting_id
            )
        ).scalar_one() + 1
        last_end_ms = db.execute(
            select(func.coalesce(func.max(TranscriptSegment.end_ms), 0)).where(
                TranscriptSegment.meeting_id == meeting_id
            )
        ).scalar_one()

    busy = live_acquire(str(user_id), plan["live_sessions"], settings.max_live_sessions)
    if busy:
        await websocket.send_json({"type": "error", "code": "server_busy"})
        await websocket.close(code=4429)
        return
    live_sessions_active.inc()

    segmenter = UtteranceSegmenter()
    segmenter.position_ms = int(last_end_ms)
    language = "auto"
    paused = False
    received_ms = 0
    processed_ms = int(last_end_ms)
    started_at = time.monotonic()
    last_warning_at = 0.0
    max_session_ms = min(
        plan["max_meeting_minutes"] * 60_000, int(minutes_left * 60_000)
    )
    finalized = False

    async def save_final(start_ms: int, end_ms: int, text: str) -> None:
        nonlocal next_idx, processed_ms
        if not text:
            processed_ms = max(processed_ms, end_ms)
            return
        idx = next_idx
        next_idx += 1
        with SessionLocal() as db:
            db.add(
                TranscriptSegment(
                    meeting_id=meeting_id, user_id=user_id, idx=idx,
                    start_ms=start_ms, end_ms=end_ms, text=text, edited=False,
                )
            )
            db.commit()
        processed_ms = max(processed_ms, end_ms)
        await websocket.send_json(
            {"type": "final", "idx": idx, "start_ms": start_ms,
             "end_ms": end_ms, "text": text}
        )

    async def process_utterances(utterances) -> None:
        loop = asyncio.get_running_loop()
        for start_ms, end_ms, pcm in utterances:
            utter_started = time.monotonic()
            text = await loop.run_in_executor(
                None, _transcribe_utterance, pcm, language
            )
            live_final_latency.observe(time.monotonic() - utter_started)
            await save_final(start_ms, end_ms, text)

    async def finalize(reason: str) -> None:
        nonlocal finalized
        if finalized:
            return
        finalized = True
        tail = segmenter.flush()
        if tail is not None:
            try:
                await process_utterances([tail])
            except Exception:
                log.exception("live_tail_transcribe_failed")
        duration_sec = max(received_ms / 1000.0, 0.0)
        with SessionLocal() as db:
            meeting = db.get(Meeting, meeting_id)
            if meeting is not None and meeting.status not in ("done", "failed"):
                meeting.status = "queued"
                meeting.duration_sec = int(round(duration_sec)) or meeting.duration_sec
                db.commit()
            # Catat pemakaian ASR sesi ini (settle), idempotent per sesi finalize.
            already = float(
                db.execute(
                    select(func.coalesce(func.sum(UsageEvent.amount), 0)).where(
                        UsageEvent.user_id == user_id,
                        UsageEvent.meeting_id == meeting_id,
                        UsageEvent.kind == "asr_seconds",
                    )
                ).scalar_one()
            )
            if duration_sec > already:
                from app.services import prices

                db.add(
                    UsageEvent(
                        user_id=user_id, meeting_id=meeting_id, kind="asr_seconds",
                        amount=duration_sec - already,
                        cost_usd=prices.asr_cost_usd(duration_sec - already),
                    )
                )
                db.commit()
        enqueue("app.jobs.finalize_live.finalize_live_meeting", str(meeting_id))
        log.info("live_session_finalized", reason=reason, received_ms=received_ms)

    try:
        # Pesan start wajib pertama, maks 5 detik.
        try:
            first = await asyncio.wait_for(websocket.receive(), timeout=5)
        except TimeoutError:
            await websocket.close(code=4408)
            return
        if first.get("type") == "websocket.disconnect":
            return
        start_msg = json.loads(first.get("text") or "{}")
        if (
            start_msg.get("type") != "start"
            or str(start_msg.get("meeting_id")) != str(meeting_id)
            or int(start_msg.get("sample_rate", 16000)) != 16000
            or start_msg.get("encoding", "pcm_s16le") != "pcm_s16le"
            or int(start_msg.get("channels", 1)) != 1
        ):
            await websocket.send_json({"type": "error", "code": "invalid_start"})
            await websocket.close(code=4400)
            return
        language = start_msg.get("language", "auto")
        with SessionLocal() as db:
            meeting = db.get(Meeting, meeting_id)
            meeting.status = "processing"
            meeting.language = language if language in ("auto", "id", "en", "mixed") else "auto"
            meeting.processing_started_at = datetime.now(UTC)
            db.commit()
        await websocket.send_json({"type": "ready"})

        while True:
            timeout = settings.ws_heartbeat_timeout_sec
            try:
                message = await asyncio.wait_for(websocket.receive(), timeout=timeout)
            except TimeoutError:
                await websocket.send_json({"type": "error", "code": "heartbeat_timeout"})
                await websocket.close(code=4408)
                break
            if message.get("type") == "websocket.disconnect":
                break
        
            if "bytes" in message and message["bytes"] is not None:
                pcm = message["bytes"]
                if len(pcm) > MAX_MESSAGE_BYTES:
                    await websocket.send_json(
                        {"type": "error", "code": "message_too_large"}
                    )
                    await websocket.close(code=4413)
                    break
                if paused:
                    continue
                frame_ms = len(pcm) // 32
                received_ms += frame_ms
                # Rate audio: jauh lebih cepat dari real-time ditutup.
                elapsed_ms = (time.monotonic() - started_at) * 1000
                if received_ms > elapsed_ms * 3 + 10_000:
                    await websocket.send_json(
                        {"type": "error", "code": "audio_too_fast"}
                    )
                    await websocket.close(code=4429)
                    break
                if received_ms > max_session_ms:
                    await websocket.send_json(
                        {"type": "error", "code": "quota_exceeded"}
                    )
                    break
                # Buffer cap: buang audio terlama yang belum diproses.
                pending_ms = received_ms - (processed_ms - int(last_end_ms))
                if pending_ms > BUFFER_CAP_MS:
                    segmenter.buffer.clear()
                    segmenter.speech = bytearray()
                    segmenter.speech_start_ms = None
                    await websocket.send_json(
                        {"type": "warning", "code": "buffer_overflow",
                         "lag_ms": int(pending_ms)}
                    )
                utterances = segmenter.feed(pcm)
                lag_ms = int(received_ms - (processed_ms - int(last_end_ms)))
                if lag_ms > 5000 and time.monotonic() - last_warning_at > 5:
                    last_warning_at = time.monotonic()
                    await websocket.send_json(
                        {"type": "warning", "code": "asr_lagging", "lag_ms": lag_ms}
                    )
                if utterances:
                    await process_utterances(utterances)
                continue

            text = message.get("text")
            if text:
                try:
                    control = json.loads(text)
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "error", "code": "invalid_message"})
                    continue
                kind = control.get("type")
                if kind == "ping":
                    await websocket.send_json({"type": "pong"})
                elif kind == "pause":
                    paused = True
                elif kind == "resume":
                    paused = False
                elif kind == "stop":
                    await finalize("stop")
                    await websocket.send_json({"type": "closed", "reason": "stop"})
                    await websocket.close(code=1000)
                    break
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("live_session_error")
    finally:
        if not finalized and received_ms > 0:
            try:
                await finalize("disconnect")
            except Exception:
                log.exception("live_finalize_on_disconnect_failed")
        live_release(str(user_id))
        live_sessions_active.dec()
