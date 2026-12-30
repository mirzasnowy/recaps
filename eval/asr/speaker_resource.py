"""Measure the existing upload pipeline inside the intended resource limits."""

import argparse
import hashlib
import json
import resource
import time
from collections import deque
from contextlib import nullcontext
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

from app.services.asr.engines import (
    FasterWhisperEngine,
    _get_fw_model,
    _read_samples,
    get_settings,
    transcribe_upload,
    wav_duration_sec,
)


def cgroup(name):
    path = Path("/sys/fs/cgroup") / name
    return path.read_text(encoding="ascii").strip() if path.exists() else None


def transcribe_with_model_handoff(path, engine, models):
    from app.services.asr import diarization

    detect = diarization.detect
    activity = []

    def staged(*args, **kwargs):
        model = _get_fw_model().model
        before = cgroup("memory.current")
        model.unload_model(to_cpu=False)
        after = cgroup("memory.current")
        try:
            return detect(*args, **kwargs)
        finally:
            speaker_peak = cgroup("memory.peak")
            model.load_model()
            activity.append(
                {
                    "before_unload_bytes": before,
                    "after_unload_bytes": after,
                    "peak_after_speaker_bytes": speaker_peak,
                    "after_reload_bytes": cgroup("memory.current"),
                }
            )

    with patch.object(diarization, "detect", staged):
        rows = transcribe_upload(str(path), "en", engine, speakers=models)
    return rows, activity


class WhisperWithRecentContext:
    """Carry reliable trailing words between decoding windows in one recording."""

    def __init__(self, model):
        self.model = model
        self.prompt = ""
        self.prompted = 0

    def transcribe(self, audio, **options):
        if self.prompt:
            options["initial_prompt"] = self.prompt
            self.prompted += 1
        self.prompt = ""
        rows, info = self.model.transcribe(audio, **options)

        def remember():
            tail = deque(maxlen=40)
            last_end = 0
            for row in rows:
                if row.avg_logprob >= -0.8 and row.no_speech_prob < 0.5:
                    tail.extend(row.text.split())
                    last_end = row.end
                yield row
            if len(audio) / 16000 - last_end <= 4 and tail:
                self.prompt = " ".join(tail)[-480:]

        return remember(), info


def transcribe_in_windows(path, engine, models, window_seconds, carry_context=False):
    from app.services.asr import long_upload

    quiet_windows = long_upload.quiet_windows
    decode_windows = long_upload.transcribe_in_windows
    windows = []
    wrapped = None

    def capture(audio, seconds):
        for start, end in quiet_windows(audio, seconds):
            windows.append((start // 16, end // 16))
            yield start, end
            print(
                f"Decoded {end / 16000:.1f}s of {len(audio) / 16000:.1f}s "
                f"(peak bytes {cgroup('memory.peak')})",
                flush=True,
            )

    def decode(model, audio, seconds, **options):
        nonlocal wrapped
        wrapped = WhisperWithRecentContext(model) if carry_context else None
        return decode_windows(wrapped or model, audio, seconds, **options)

    with (
        patch.object(get_settings(), "diarization_asr_window_seconds", window_seconds),
        patch.object(long_upload, "quiet_windows", capture),
        patch.object(long_upload, "transcribe_in_windows", decode),
    ):
        rows = transcribe_upload(str(path), "en", engine, speakers=models)
    if not windows:
        windows = [(0, round(wav_duration_sec(str(path)) * 1000))]
    return rows, windows, wrapped.prompted if wrapped else 0


def capture_word_times():
    from app.services.asr import diarization
    from speaker_long_quality import tokens

    words = []
    attribute = diarization.attribute

    def collect(segments, turns):
        attribute(segments, turns)
        for segment in segments:
            middle = (segment.start_ms + segment.end_ms) // 2
            words.extend((middle, t) for t in tokens(segment.text))

    return words, patch.object(diarization, "attribute", collect)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models")
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument(
        "--stage",
        choices=(
            "upload",
            "asr",
            "diarization",
            "handoff",
            "windows",
            "windows-context",
        ),
        default="upload",
    )
    parser.add_argument("--gold", type=Path)
    parser.add_argument("--meeting", default="EN2002c")
    parser.add_argument("--offset", type=int, default=180)
    parser.add_argument("--seed", type=int)
    parser.add_argument(
        "--window-seconds", type=int, choices=(180, 240, 300), default=240
    )
    args = parser.parse_args()
    windowed = args.stage in ("windows", "windows-context")

    engine = FasterWhisperEngine()
    with args.results.open("w", encoding="utf8") as output:
        for name, expected_s in (("silence", 2), ("meeting", 1800)):
            if args.seed is not None:
                from ctranslate2 import set_random_seed

                set_random_seed(args.seed)
            path = args.fixtures / (name + ".wav")
            seconds = wav_duration_sec(str(path))
            if seconds != expected_s:
                raise ValueError(f"{name}: unexpected duration {seconds}")

            started = time.monotonic()
            handoffs = []
            windows = []
            prompted_windows = 0
            words, capture = (
                capture_word_times()
                if args.gold and name == "meeting"
                else ([], nullcontext())
            )
            with capture:
                if args.stage == "diarization":
                    from app.services.asr.diarization import detect

                    segments = detect(_read_samples(str(path)), Path(args.models))
                    labeled = len(segments)
                elif args.stage == "handoff":
                    segments, handoffs = transcribe_with_model_handoff(
                        path, engine, args.models
                    )
                    labeled = sum(bool(s.speaker) for s in segments)
                elif windowed:
                    segments, windows, prompted_windows = transcribe_in_windows(
                        path,
                        engine,
                        args.models,
                        args.window_seconds,
                        carry_context=args.stage == "windows-context",
                    )
                    labeled = sum(bool(s.speaker) for s in segments)
                else:
                    models = args.models if args.stage == "upload" else ""
                    segments = transcribe_upload(
                        str(path), "en", engine, speakers=models
                    )
                    labeled = sum(bool(s.speaker) for s in segments)
            elapsed = time.monotonic() - started
            if name == "silence" and segments:
                raise ValueError("Silence generated transcription")
            if name == "meeting" and not segments:
                raise ValueError("The full meeting produced no transcript")
            if (
                name == "meeting"
                and args.stage == "handoff"
                and (not handoffs or not labeled)
            ):
                raise ValueError("The acoustic pass did not finish during the handoff")

            if windowed and (
                not windows
                or windows[0][0] != 0
                or windows[-1][1] != expected_s * 1000
                or any(left[1] != right[0] for left, right in pairwise(windows))
                or any(
                    not 0 <= s.start_ms < s.end_ms <= expected_s * 1000
                    for s in segments
                )
            ):
                raise ValueError(
                    "Whisper windows or segments do not follow the source clock"
                )

            receipt = {
                "case": name,
                "stage": args.stage,
                "audio_seconds": seconds,
                "processing_seconds": elapsed,
                "real_time_factor": elapsed / seconds,
                "segments": len(segments),
                "labeled_segments": labeled,
                "segment_sha256": hashlib.sha256(
                    json.dumps(
                        [vars(segment) for segment in segments],
                        ensure_ascii=False,
                        sort_keys=True,
                    ).encode("utf8")
                ).hexdigest(),
                "process_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "container_memory_limit_bytes": cgroup("memory.max"),
                "container_peak_bytes": cgroup("memory.peak"),
                "cpu_quota": cgroup("cpu.max"),
                "memory_events": cgroup("memory.events"),
                "handoffs": handoffs,
                "asr_window_count": len(windows),
                "prompted_windows": prompted_windows,
                "seed": args.seed,
            }
            if args.gold and name == "meeting":
                from speaker_long_quality import (
                    diagnostic_word_errors,
                    reference_words,
                    seam_boundaries,
                )

                reference = reference_words(
                    args.gold, args.meeting, args.offset, expected_s
                )
                if not reference or not words:
                    raise ValueError(
                        "No manual reference or upload word timing was captured"
                    )
                boundaries = seam_boundaries(path, args.window_seconds)
                if windows and boundaries != [end for _, end in windows[:-1]]:
                    raise ValueError(
                        "The scorer and upload pipeline disagree on seam positions"
                    )
                receipt["recording"] = args.meeting
                receipt["offset_seconds"] = args.offset
                receipt["window_seconds"] = args.window_seconds
                with path.open("rb") as signal:
                    receipt["wav_sha256"] = hashlib.file_digest(
                        signal, "sha256"
                    ).hexdigest()
                receipt["word_diagnostic"] = diagnostic_word_errors(
                    reference, words, boundaries, expected_s
                )
            output.write(json.dumps(receipt) + "\n")
            output.flush()
            print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
