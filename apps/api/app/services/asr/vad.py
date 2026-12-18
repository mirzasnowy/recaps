"""VAD untuk pseudo-streaming Strategi B (Bagian 10.4).

Silero VAD ONNX bila SILERO_VAD_MODEL menunjuk model.onnx; fallback energy
VAD (RMS per jendela 512 sampel @16kHz). Utterance selesai setelah jeda
500-700 ms atau mencapai maks 20 detik.
"""

import math
import struct

from app.config import get_settings
from app.observability import get_logger

log = get_logger("recaps.vad")

SAMPLE_RATE = 16000
FRAME_SAMPLES = 512
SILENCE_MS = 600
MAX_UTTERANCE_MS = 20_000
ENERGY_RMS_THRESHOLD = 500.0  # skala int16


class EnergyVad:
    name = "energy"

    def is_speech(self, pcm_frame: bytes) -> bool:
        if len(pcm_frame) < 2:
            return False
        count = len(pcm_frame) // 2
        samples = struct.unpack(f"<{count}h", pcm_frame[: count * 2])
        rms = math.sqrt(sum(s * s for s in samples) / count)
        return rms >= ENERGY_RMS_THRESHOLD


class SileroVad:
    name = "silero_onnx"

    def __init__(self, model_path: str):
        import onnxruntime as ort

        self.sess = ort.InferenceSession(
            model_path, providers=["CPUExecutionProvider"]
        )
        self._state = None
        self._context = None

    def is_speech(self, pcm_frame: bytes) -> bool:
        import numpy as np

        count = len(pcm_frame) // 2
        samples = (
            np.frombuffer(pcm_frame[: count * 2], dtype=np.int16).astype(np.float32)
            / 32768.0
        )
        if len(samples) < FRAME_SAMPLES:
            samples = np.pad(samples, (0, FRAME_SAMPLES - len(samples)))
        x = samples[:FRAME_SAMPLES][None, :]
        if self._state is None:
            self._state = np.zeros((2, 1, 128), dtype=np.float32)
            self._context = np.zeros((1, 64), dtype=np.float32)
        feed = {
            "input": np.concatenate([self._context, x], axis=1),
            "state": self._state,
            "sr": np.array(SAMPLE_RATE, dtype=np.int64),
        }
        out, state = self.sess.run(None, feed)
        self._state = state
        self._context = x[:, -64:]
        return float(out[0][0]) >= 0.5


_vad = None


def get_vad():
    global _vad
    if _vad is None:
        model = get_settings().silero_vad_model
        if model:
            try:
                _vad = SileroVad(model)
            except Exception:
                log.exception("silero_vad_load_failed_fallback_energy")
                _vad = EnergyVad()
        else:
            _vad = EnergyVad()
    return _vad


class UtteranceSegmenter:
    """Kumpulkan PCM; keluarkan utterance saat jeda cukup atau maks tercapai."""

    def __init__(self, vad=None):
        self.vad = vad or get_vad()
        self.buffer = bytearray()
        self.speech = bytearray()
        self.speech_start_ms: int | None = None
        self.silence_ms = 0
        self.position_ms = 0  # posisi timeline audio yang sudah dikonsumsi frame

    def feed(self, pcm: bytes) -> list[tuple[int, int, bytes]]:
        """Kembalikan daftar (start_ms, end_ms, pcm) utterance yang selesai."""
        done: list[tuple[int, int, bytes]] = []
        self.buffer.extend(pcm)
        frame_bytes = FRAME_SAMPLES * 2
        frame_ms = FRAME_SAMPLES * 1000 // SAMPLE_RATE
        while len(self.buffer) >= frame_bytes:
            frame = bytes(self.buffer[:frame_bytes])
            del self.buffer[:frame_bytes]
            if self.vad.is_speech(frame):
                if self.speech_start_ms is None:
                    self.speech_start_ms = self.position_ms
                self.speech.extend(frame)
                self.silence_ms = 0
            elif self.speech_start_ms is not None:
                self.speech.extend(frame)
                self.silence_ms += frame_ms
            self.position_ms += frame_ms
            if self.speech_start_ms is not None and (
                self.silence_ms >= SILENCE_MS
                or len(self.speech) // 32 >= MAX_UTTERANCE_MS
            ):
                done.append(self._flush())
        return done

    def flush(self) -> tuple[int, int, bytes] | None:
        if self.speech_start_ms is None or not self.speech:
            # Sisa buffer belum membentuk frame penuh: abaikan bila senyap.
            self.buffer.clear()
            return None
        if self.buffer:
            self.speech.extend(self.buffer)
            self.buffer.clear()
        return self._flush()

    def _flush(self) -> tuple[int, int, bytes]:
        start = self.speech_start_ms or 0
        duration_ms = len(self.speech) // 32  # 32 byte per ms @16kHz s16le
        result = (start, start + duration_ms, bytes(self.speech))
        self.speech = bytearray()
        self.speech_start_ms = None
        self.silence_ms = 0
        return result
