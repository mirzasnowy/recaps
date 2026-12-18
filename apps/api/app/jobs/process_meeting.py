"""Job process_meeting, idempotent persis Bagian 9.2."""

import shutil
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from app.db import SessionLocal
from app.jobs.common import get_meeting_or_none, replace_segments_and_chunks, save_summary
from app.models import Meeting, User
from app.observability import asr_rtf, get_logger
from app.plans import plan_for
from app.services import quota, storage
from app.services.asr.base import AsrError, language_for
from app.services.asr.engines import get_asr_engine
from app.services.llm.base import LlmUnavailable
from app.services.summary import summarize_segments

log = get_logger("recaps.job.process_meeting")

ERROR_CODES = {
    "unsupported_format", "audio_too_long", "quota_exceeded",
    "asr_failed", "llm_failed", "internal_error",
}


class UnsupportedAudio(Exception):
    pass


class AudioTooLong(Exception):
    pass


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, timeout=timeout, check=True, capture_output=True)


def to_wav_16k_mono(src: str, workdir: str) -> str:
    out = str(Path(workdir) / "audio.wav")
    try:
        _run(
            ["ffmpeg", "-nostdin", "-y", "-i", src, "-vn", "-ac", "1",
             "-ar", "16000", "-c:a", "pcm_s16le", out],
            timeout=900,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise UnsupportedAudio() from exc
    return out


def probe_duration(wav: str) -> float:
    try:
        result = _run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", wav],
            timeout=60,
        )
        return float(result.stdout.decode().strip())
    except Exception as exc:
        raise UnsupportedAudio() from exc


def _mark_failed(meeting_id, error_code: str, compensate: bool) -> None:
    assert error_code in ERROR_CODES
    with SessionLocal() as db:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None:
            return
        meeting.status = "failed"
        meeting.error_code = error_code
        user_id = meeting.user_id
        db.commit()
    if compensate:
        with SessionLocal() as db:
            quota.compensate_asr_seconds(db, user_id, meeting_id)


def _retries_left() -> int:
    """Sisa retry RQ; 0 bila inline/tes (kegagalan dianggap permanen)."""
    try:
        from rq import get_current_job

        job = get_current_job()
        if job is None:
            return 0
        return int(job.retries_left or 0)
    except Exception:
        return 0


def _apply_audio_retention(meeting_id) -> None:
    with SessionLocal() as db:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None or meeting.status != "done" or not meeting.audio_key:
            return
        user = db.get(User, meeting.user_id)
        if user is not None and user.audio_retention_days == 0:
            storage.delete_object(meeting.audio_key)
            meeting.audio_key = None
            db.commit()


def process_meeting(meeting_id: str) -> None:
    with SessionLocal() as db:
        meeting = get_meeting_or_none(db, meeting_id)
        if meeting is None or meeting.status == "done":
            return
        if not meeting.audio_key:
            meeting.status = "failed"
            meeting.error_code = "internal_error"
            db.commit()
            return
        meeting.status = "processing"
        meeting.error_code = None
        meeting.processing_started_at = datetime.now(UTC)
        db.commit()
        mid, user_id = meeting.id, meeting.user_id
        audio_key, language = meeting.audio_key, meeting.language

    workdir = tempfile.mkdtemp(prefix="recaps-")
    try:
        src = str(Path(workdir) / "input.bin")
        storage.download_to(audio_key, src)
        wav = to_wav_16k_mono(src, workdir)
        duration = probe_duration(wav)

        with SessionLocal() as db:
            user = db.get(User, user_id)
            plan = plan_for(user.plan if user else "free")
            if duration > plan["max_meeting_minutes"] * 60:
                raise AudioTooLong()
            meeting = db.get(Meeting, mid)
            meeting.duration_sec = int(round(duration))

        with SessionLocal() as db:
            user = db.get(User, user_id)
            quota.reserve_asr_seconds(db, user, mid, duration)

        engine = get_asr_engine()
        asr_started = time.perf_counter()
        segments = engine.transcribe(wav, language_for(language))
        if duration > 0:
            asr_rtf.labels(engine=engine.name, mode="batch").observe(
                (time.perf_counter() - asr_started) / duration
            )
        segments = sorted(
            (s for s in segments if s.text.strip()), key=lambda s: s.start_ms
        )

        with SessionLocal() as db, db.begin():
            meeting = db.get(Meeting, mid)
            meeting.duration_sec = int(round(duration))
            replace_segments_and_chunks(db, meeting, segments)

        summary = summarize_segments(segments)
        with SessionLocal() as db, db.begin():
            meeting = db.get(Meeting, mid)
            save_summary(db, meeting, summary)
            meeting.status = "done"
            meeting.error_code = None
    except quota.QuotaExceeded:
        _mark_failed(mid, "quota_exceeded", compensate=True)
    except AudioTooLong:
        _mark_failed(mid, "audio_too_long", compensate=True)
    except UnsupportedAudio:
        _mark_failed(mid, "unsupported_format", compensate=True)
    except AsrError:
        log.warning("process_meeting_asr_failed", meeting_id=str(mid))
        permanent = _retries_left() == 0
        _mark_failed(mid, "asr_failed", compensate=permanent)
        if not permanent:
            raise
    except LlmUnavailable:
        log.warning("process_meeting_llm_failed", meeting_id=str(mid))
        permanent = _retries_left() == 0
        _mark_failed(mid, "llm_failed", compensate=permanent)
        if not permanent:
            raise
    except Exception:
        log.exception("process_meeting_failed", meeting_id=str(mid))
        permanent = _retries_left() == 0
        _mark_failed(mid, "internal_error", compensate=permanent)
        if not permanent:
            raise
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        _apply_audio_retention(mid)
