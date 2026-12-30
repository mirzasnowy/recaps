"""Implementasi ASR: faster-whisper (baseline), sherpa-onnx (adapter),
dan FakeAsrEngine deterministik untuk tes (ASR_ENGINE=fake).
Model dimuat sekali per proses (lazy singleton), bukan per job.
"""

import os
import wave
from pathlib import Path

from app.config import get_settings
from app.observability import get_logger
from app.services.asr.base import AsrEngine, AsrError, AsrSegment

log = get_logger("recaps.asr")


def transcribe_upload(path: str, language: str | None, engine: AsrEngine, *,
                       speakers: str = "", nemotron: bool = False) -> list[AsrSegment]:
    turns = None
    if nemotron and isinstance(engine, FasterWhisperEngine):
        from app.services.asr.nemotron_upload import predict_upload

        try:
            # Complete the acoustic child process before loading Whisper.
            turns = predict_upload(path, round(wav_duration_sec(path) * 1000),
                                   get_settings(), language=language)
        except Exception:
            log.warning("nemotron_upload_unavailable")
    if language == "mixed" and isinstance(engine, FasterWhisperEngine):
        return engine.transcribe_mixed_upload(path, speakers, acoustic_turns=turns)
    if (speakers or turns) and isinstance(engine, FasterWhisperEngine):
        settings = get_settings()
        if settings.diarization_speech_recovery or settings.diarization_asr_window_seconds:
            return engine.transcribe(
                path, language, speakers=speakers, acoustic_turns=turns,
                recover_speech=settings.diarization_speech_recovery,
                window_seconds=settings.diarization_asr_window_seconds,
            )
        return engine.transcribe(path, language, speakers=speakers, acoustic_turns=turns)
    return engine.transcribe(path, language)


def wav_duration_sec(path: str) -> float:
    try:
        with wave.open(path, "rb") as wf:
            return wf.getnframes() / float(wf.getframerate() or 16000)
    except Exception:
        return 0.0


def _read_samples(wav_path: str):
    """Both the live recorder and the upload worker already emit mono PCM."""
    import numpy as np

    with wave.open(wav_path, "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
            raise AsrError("Expected a normalized 16 kHz mono PCM16 recording")
        frames = wav.readframes(wav.getnframes())
    samples = np.frombuffer(frames, dtype="<i2").astype(np.float32)
    samples /= 32768
    return samples


# --- faster-whisper ---
_fw_model = None


def _get_fw_model():
    global _fw_model
    if _fw_model is None:
        from faster_whisper import WhisperModel

        settings = get_settings()
        model = WhisperModel(
            settings.asr_model, device="cpu", compute_type="int8",
            cpu_threads=settings.asr_cpu_threads,
        )
        if settings.asr_blocked_features:
            from importlib.metadata import version

            if version("faster-whisper") == "1.2.1":
                from app.services.asr.whisper_features import BlockedWhisperFeatures

                model.feature_extractor = BlockedWhisperFeatures(model.feature_extractor)
            else:
                log.warning("blocked_whisper_features_unavailable")
        _fw_model = model
    return _fw_model


def _mixed_regions(audio):
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    return get_speech_timestamps(audio, VadOptions(
        min_silence_duration_ms=320,
        max_speech_duration_s=12,
        speech_pad_ms=240,
    ))


def _mixed_language_windows(model, audio, start: int, end: int):
    if end <= start:
        return
    # VAD sometimes groups speakers across a short pause. Recheck both sides of
    # one quiet boundary in long regions, while preserving their source offsets.
    if end - start >= 6 * 16000:
        import numpy as np

        frame = 1600  # 100 ms
        first = start + 3 * 16000
        available = end - 3 * 16000 - first
        frames = audio[first:first + (available // frame) * frame].reshape(-1, frame)
        if len(frames):
            energy = np.mean(np.square(frames), axis=1)
            quietest = int(np.argmin(energy))
            if energy[quietest] < 0.0001 and energy[quietest] < np.mean(energy) / 4:
                split = first + quietest * frame + frame // 2
                left, left_confidence, _ = model.detect_language(audio=audio[start:split])
                right, right_confidence, _ = model.detect_language(audio=audio[split:end])
                if {left, right} == {"id", "en"} and min(left_confidence, right_confidence) >= 0.8:
                    yield start, split, left
                    yield split, end, right
                    return
    _, _, scores = model.detect_language(audio=audio[start:end])
    language = next((code for code, _ in scores if code in {"id", "en"}), "id")
    yield start, end, language


def _speaker_regions(regions, turns):
    # Re-check language when speakers change in a shared VAD region. Do not
    # clip overlapping speech or split off fragments too short for detection.
    boundaries = [
        (a.end + b.start) * 8 for a, b in zip(turns, turns[1:], strict=False)
        if a.speaker != b.speaker and 0 <= b.start - a.end <= 600
    ]
    for region in regions:
        start, end = region["start"], region["end"]
        for point in boundaries:
            if start + 24000 <= point <= end - 24000:
                yield start, point
                start = point
        yield start, end


class FasterWhisperEngine:
    name = "faster_whisper"

    def transcribe_mixed_upload(
        self, wav_path: str, speakers: str = "", *, acoustic_turns=None,
    ) -> list[AsrSegment]:
        # Run language detection per speech region, including for clips under 30 seconds.
        try:
            model = _get_fw_model()
            audio = _read_samples(wav_path)
            segments = []
            aligned = []
            turns = acoustic_turns
            if speakers and turns is None:
                from app.services.asr.diarization import detect

                try:
                    turns = detect(audio, Path(speakers))
                except Exception:
                    log.warning("speakers_unavailable")
            for start, end in _speaker_regions(_mixed_regions(audio), turns or []):
                for left, right, language in _mixed_language_windows(model, audio, start, end):
                    options = dict(
                        language=language, task="transcribe", vad_filter=False,
                        condition_on_previous_text=False, no_repeat_ngram_size=3,
                        word_timestamps=bool(turns or speakers),
                    )
                    if acoustic_turns:
                        # Retry uncertain windows with the standard search. Avoid
                        # spending the larger beam on every short turn.
                        stream, _ = model.transcribe(audio[left:right], beam_size=2, **options)
                        rows = list(stream)
                        if not rows or any(row.avg_logprob < -0.9 for row in rows):
                            rows, _ = model.transcribe(audio[left:right], beam_size=5, **options)
                    else:
                        rows, _ = model.transcribe(audio[left:right], beam_size=5, **options)
                    for row in rows:
                        text = row.text.strip()
                        offset = max(left // 16, int(left / 16 + row.start * 1000))
                        until = min(right // 16, int(left / 16 + row.end * 1000))
                        if text and 0 <= offset < until:
                            segments.append(AsrSegment(offset, until, text, language=language))
                            if turns:
                                aligned.append((row, left // 16))
            if aligned and turns:
                from app.services.asr.diarization import label_upload

                return label_upload(audio, segments, aligned, speakers, turns=turns)
            return segments
        except Exception as exc:
            raise AsrError(str(exc)) from exc

    def transcribe(self, wav_path: str, language: str | None, *,
                   speakers: str = "", recover_speech: bool = False,
                   window_seconds: int = 0, acoustic_turns=None) -> list[AsrSegment]:
        try:
            mixed = language == "mixed"
            audio = _read_samples(wav_path)
            model = _get_fw_model()
            label_speakers = bool(speakers or acoustic_turns)
            options = dict(
                word_timestamps=label_speakers,
                language=None if mixed else language,
                multilingual=mixed,
                condition_on_previous_text=not mixed,
                vad_filter=True,
                beam_size=5,
            )
            if label_speakers and language in {"id", "en"} and window_seconds:
                from app.services.asr.long_upload import transcribe_in_windows

                segs, _info = transcribe_in_windows(
                    model, audio, max(60, window_seconds), **options
                )
            else:
                segs, _info = model.transcribe(audio, **options)
            detected = getattr(_info, "language", None)
            rows = list(segs)
            segments = [
                AsrSegment(
                    int(s.start * 1000), int(s.end * 1000), s.text.strip(),
                    language=detected if not mixed and detected in {"id", "en"} else None,
                )
                for s in rows
                if s.text.strip()
            ]
            if label_speakers and (segments or recover_speech):
                from app.services.asr.diarization import detect, label_upload

                text_rows = [row for row in rows if row.text.strip()]
                aligned = [(row, 0) for row in text_rows]
                turns = acoustic_turns
                if recover_speech and detected in {"id", "en"} and not mixed:
                    from app.services.asr.recovery import recover_missed_speech

                    try:
                        if turns is None:
                            turns = detect(audio, Path(speakers))
                        additions = recover_missed_speech(
                            audio, model, detected, segments, text_rows, turns
                        )
                        if additions:
                            ordered = sorted(
                                list(zip(segments, aligned, strict=True))
                                + [(r.segment, (r, r.offset_ms)) for r in additions],
                                key=lambda pair: pair[0].start_ms,
                            )
                            segments = [segment for segment, _ in ordered]
                            aligned = [timing for _, timing in ordered]
                            log.info("speech_recovery_finished", segments=len(additions))
                    except Exception:
                        if turns is None:
                            turns = []
                        log.warning("speech_recovery_unavailable")
                if turns is None:
                    return label_upload(audio, segments, aligned, speakers)
                return label_upload(audio, segments, aligned, speakers, turns=turns)
            return segments
        except Exception as exc:
            raise AsrError(str(exc)) from exc


# --- sherpa-onnx ---
class SherpaEngine:
    """Adapter sherpa-onnx. Mendukung model Whisper ONNX (encoder/decoder/
    tokens) dan transducer (encoder/decoder/joiner/tokens) di
    SHERPA_MODEL_DIR. Ketersediaan model bahasa Indonesia harus dicek lewat
    spike S1, jangan diasumsikan."""

    name = "sherpa_onnx"

    def __init__(self, model_dir: str):
        import sherpa_onnx

        files = {p.name for p in Path(model_dir).iterdir()} if model_dir else set()

        def pick(*names: str) -> str:
            for name in names:
                if name in files:
                    return os.path.join(model_dir, name)
            raise AsrError(f"model sherpa tidak lengkap: {names}")

        tokens = pick("tokens.txt")
        if any("joiner" in f for f in files):
            self.recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
                encoder=pick("encoder.onnx"),
                decoder=pick("decoder.onnx"),
                joiner=pick("joiner.onnx"),
                tokens=tokens,
                num_threads=2,
            )
        else:
            self.recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
                encoder=pick("encoder.onnx", "small-encoder.onnx"),
                decoder=pick("decoder.onnx", "small-decoder.onnx"),
                tokens=tokens,
                num_threads=2,
                language="id",
                task="transcribe",
            )

    def transcribe(self, wav_path: str, language: str | None) -> list[AsrSegment]:
        try:
            samples = _read_samples(wav_path)
            rate = 16000
            stream = self.recognizer.create_stream()
            stream.accept_waveform(rate, samples)
            self.recognizer.decode_stream(stream)
            text = stream.result.text.strip()
            duration_ms = int(len(samples) / rate * 1000) if rate else 0
            return [AsrSegment(0, duration_ms, text)] if text else []
        except AsrError:
            raise
        except Exception as exc:
            raise AsrError(str(exc)) from exc


# --- Fake untuk tes ---
_FAKE_SENTENCES = [
    "Selamat pagi semua, kita mulai rapat sprint planning hari ini dengan membahas "
    "progres pengembangan fitur transkripsi dan ringkasan otomatis untuk pengguna.",
    "Klien bilang deadline proyek adalah tanggal 5 Desember dan budget yang disetujui "
    "sebesar 50 juta rupiah untuk tahap pertama pengerjaan ini.",
    "Budi akan menyiapkan dokumen spesifikasi teknis sebelum hari Jumat dan Sari harus "
    "mengirim laporan pengujian kepada klien paling lambat tanggal 3 Desember.",
    "Kita sepakat memakai pendekatan bertahap, mengukur latency dan biaya setiap minggu, "
    "lalu memutuskan prioritas berikutnya berdasarkan data pemakaian nyata dari pengguna awal.",
]


class FakeAsrEngine:
    """Deterministik: teks tetap dibagi merata mengikuti durasi wav."""

    name = "fake"

    def transcribe(self, wav_path: str, language: str | None) -> list[AsrSegment]:
        duration_ms = max(int(wav_duration_sec(wav_path) * 1000), 4000)
        count = len(_FAKE_SENTENCES)
        step = duration_ms // count
        return [
            AsrSegment(
                start_ms=i * step,
                end_ms=(i + 1) * step if i < count - 1 else duration_ms,
                text=text,
            )
            for i, text in enumerate(_FAKE_SENTENCES)
        ]


_engine = None


def get_asr_engine():
    global _engine
    if _engine is not None:
        return _engine
    settings = get_settings()
    kind = (settings.asr_engine or "faster_whisper").lower()
    if kind == "fake":
        _engine = FakeAsrEngine()
    elif kind == "sherpa":
        try:
            import sherpa_onnx  # noqa: F401

            if not settings.sherpa_model_dir:
                raise AsrError("SHERPA_MODEL_DIR kosong")
            _engine = SherpaEngine(settings.sherpa_model_dir)
        except Exception:
            if not settings.is_dev:
                raise AsrError("Configured ASR unavailable") from None
            log.exception("sherpa_unavailable_fallback_faster_whisper")
            _engine = FasterWhisperEngine()
    else:
        _engine = FasterWhisperEngine()
    log.info("asr_engine_ready", engine=_engine.name)
    return _engine
