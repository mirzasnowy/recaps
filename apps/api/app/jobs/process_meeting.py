"""Job process_meeting, idempotent persis Bagian 9.2."""

import json
import math
import shutil
import subprocess
import tempfile
import time
import wave
from datetime import UTC, datetime
from pathlib import Path

from app.config import get_settings
from app.db import SessionLocal
from app.jobs.common import get_meeting_or_none, replace_segments_and_chunks, save_summary
from app.models import GroqCredential, Meeting, User
from app.observability import asr_rtf, get_logger
from app.plans import plan_for
from app.services import quota, storage
from app.services.asr.base import AsrError, language_for
from app.services.asr.engines import get_asr_engine, transcribe_upload
from app.services.llm.account import AccountLlmUnavailable, for_account
from app.services.llm.base import LlmUnavailable
from app.services.summary import summarize_segments

log = get_logger("recaps.job.process_meeting")

ERROR_CODES = {
    "unsupported_format", "audio_too_long", "quota_exceeded",
    "asr_failed", "llm_failed", "account_llm_unavailable", "internal_error",
}


class UnsupportedAudio(Exception):
    pass


class AudioTooLong(Exception):
    pass


FORMATS = "wav,mp3,mov,matroska,webm,aac"


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, timeout=timeout, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def inspect_audio(src: str) -> float | None:
    try:
        result = _run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist",
             FORMATS, "-probesize", "1048576",
             "-analyzeduration", "3000000", "-select_streams", "a:0",
             "-show_entries", "format=format_name,duration:stream=channels,sample_rate",
             "-of", "json", src],
            timeout=12,
        )
        info = json.loads(result.stdout)
        stream = info["streams"][0]
        channels, rate = int(stream["channels"]), int(stream["sample_rate"])
        if not 1 <= channels <= 8 or not 8000 <= rate <= 192000:
            raise ValueError("unsupported channels or sample rate")
        raw = info["format"].get("duration", "N/A")
        if raw == "N/A":
            return None  # Some browser-produced WebM files omit a duration header.
        duration = float(raw)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("invalid duration")
        return duration
    except (ValueError, KeyError, IndexError, subprocess.SubprocessError) as exc:
        raise UnsupportedAudio() from exc


def to_wav_16k_mono(src: str, workdir: str, max_seconds: int) -> str:
    out = str(Path(workdir) / "audio.wav")
    try:
        _run(
            ["ffmpeg", "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file",
             "-format_whitelist", FORMATS,
             "-probesize", "1048576", "-analyzeduration", "3000000", "-threads", "1",
             "-i", src, "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", str(max_seconds + 1),
             "-fs", str(32_000 * (max_seconds + 2)), "-filter_threads", "1", "-ac", "1",
             "-ar", "16000", "-c:a", "pcm_s16le", out],
            timeout=180,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise UnsupportedAudio() from exc
    return out


def probe_duration(wav: str) -> float:
    try:
        with wave.open(wav, "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
        if not duration:
            raise UnsupportedAudio()
        return duration
    except (OSError, EOFError, wave.Error) as exc:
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
        if (user is not None and user.audio_retention_days == 0
                and storage.delete_object(meeting.audio_key)):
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
        user = db.get(User, user_id)
        max_seconds = plan_for(user.plan if user else "free")["max_meeting_minutes"] * 60

    workdir = tempfile.mkdtemp(prefix="recaps-")
    try:
        src = str(Path(workdir) / "input.bin")
        source_limit = get_settings().max_upload_bytes
        size = storage.head_size(audio_key)
        if size is None or not 0 < size <= source_limit:
            raise UnsupportedAudio()
        try:
            storage.download_to(audio_key, src, limit=source_limit)
        except ValueError as exc:
            raise UnsupportedAudio() from exc
        estimated = inspect_audio(src)
        if estimated is not None:
            if estimated > max_seconds:
                raise AudioTooLong()
            with SessionLocal() as db:
                quota.reserve_asr_seconds(db, db.get(User, user_id), mid, estimated)
        wav = to_wav_16k_mono(src, workdir, max_seconds)
        duration = probe_duration(wav)
        if duration > max_seconds:
            raise AudioTooLong()

        with SessionLocal() as db:
            user = db.get(User, user_id)
            quota.reserve_asr_seconds(db, user, mid, duration)

        engine = get_asr_engine()
        asr_started = time.perf_counter()
        settings = get_settings()
        eligible = 2 <= duration <= 1800
        models = settings.diarization_model_dir if eligible else ""
        nemotron = eligible and bool(settings.diarization_nemotron_model_dir)
        if models or nemotron:
            segments = transcribe_upload(
                wav, language_for(language), engine, speakers=models, nemotron=nemotron,
            )
        else:
            segments = transcribe_upload(wav, language_for(language), engine)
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

        with SessionLocal() as db:
            groq = for_account(db, meeting.user_id)
            connection = db.get(GroqCredential, meeting.user_id)
        # Browser keys never enter the background queue. The meeting can display
        # its transcript immediately and ask for the user's browser key for AI.
        try:
            summary = (None if connection and connection.storage == "browser"
                       else summarize_segments(segments, groq, language=language))
            ai_error = None
        except AccountLlmUnavailable:
            summary = None
            ai_error = "account_llm_unavailable"
        with SessionLocal() as db, db.begin():
            meeting = db.get(Meeting, mid)
            if summary is not None:
                save_summary(db, meeting, summary)
            meeting.status = "done"
            meeting.error_code = ai_error
    except quota.QuotaExceeded:
        _mark_failed(mid, "quota_exceeded", compensate=True)
    except AudioTooLong:
        _mark_failed(mid, "audio_too_long", compensate=True)
    except UnsupportedAudio:
        _mark_failed(mid, "unsupported_format", compensate=True)
    except AsrError:
        log.warning("process_meeting_asr_failed")
        permanent = _retries_left() == 0
        _mark_failed(mid, "asr_failed", compensate=permanent)
        if not permanent:
            raise
    except LlmUnavailable:
        log.warning("process_meeting_llm_failed")
        permanent = _retries_left() == 0
        _mark_failed(mid, "llm_failed", compensate=permanent)
        if not permanent:
            raise
    except Exception as error:
        log.error("process_meeting_failed", error_type=type(error).__name__)
        permanent = _retries_left() == 0
        _mark_failed(mid, "internal_error", compensate=permanent)
        if not permanent:
            raise
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        _apply_audio_retention(mid)
