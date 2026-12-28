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


def transcribe_upload(path: str, language: str | None, engine: AsrEngine) -> list[AsrSegment]:
    if language == "mixed" and isinstance(engine, FasterWhisperEngine):
        return engine.transcribe_mixed_upload(path)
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

        _fw_model = WhisperModel(
            get_settings().asr_model, device="cpu", compute_type="int8",
            cpu_threads=get_settings().asr_cpu_threads,
        )
    return _fw_model


def _mixed_regions(audio):
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    return get_speech_timestamps(audio, VadOptions(
        min_silence_duration_ms=320,
        max_speech_duration_s=12,
        speech_pad_ms=240,
    ))


class FasterWhisperEngine:
    name = "faster_whisper"

    def transcribe_mixed_upload(self, wav_path: str) -> list[AsrSegment]:
        # Run language detection per speech region, including for clips under 30 seconds.
        try:
            model = _get_fw_model()
            audio = _read_samples(wav_path)
            speech = _mixed_regions(audio)
            segments = []
            for region in speech:
                start, end = region["start"], region["end"]
                if end <= start:
                    continue
                samples = audio[start:end]
                _language, _probability, scores = model.detect_language(audio=samples)
                preferred = next((code for code, _ in scores if code in {"id", "en"}), "id")
                rows, _ = model.transcribe(
                    samples, language=preferred, vad_filter=False, condition_on_previous_text=False,
                    beam_size=5, no_repeat_ngram_size=3,
                )
                for row in rows:
                    text = row.text.strip()
                    offset = max(start // 16, int(start / 16 + row.start * 1000))
                    until = min(end // 16, int(start / 16 + row.end * 1000))
                    if text and 0 <= offset < until:
                        segments.append(AsrSegment(offset, until, text))
            return segments
        except Exception as exc:
            raise AsrError(str(exc)) from exc

    def transcribe(self, wav_path: str, language: str | None) -> list[AsrSegment]:
        try:
            mixed = language == "mixed"
            segs, _info = _get_fw_model().transcribe(
                _read_samples(wav_path),
                language=None if mixed else language,
                multilingual=mixed,
                condition_on_previous_text=not mixed,
                vad_filter=True,
                beam_size=5,
            )
            return [
                AsrSegment(int(s.start * 1000), int(s.end * 1000), s.text.strip())
                for s in segs
                if s.text.strip()
            ]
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
