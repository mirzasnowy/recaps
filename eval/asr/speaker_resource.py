"""Measure the existing upload pipeline inside the intended resource limits."""

import argparse
import hashlib
import json
import resource
import time
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

from app.services.asr.engines import (
    FasterWhisperEngine,
    _get_fw_model,
    _read_samples,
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


def bounded_windows(audio, limit_seconds=240):
    import numpy as np

    maximum = limit_seconds * 16000
    start = 0
    while start + maximum < len(audio):
        target = start + maximum
        # Prefer the quietest 100 ms near the end of each window.
        tail = audio[target - 24000 : target].reshape(-1, 1600)
        frames = np.mean(np.square(tail), axis=1)
        candidate = int(np.argmin(frames))
        end = target - 24000 + candidate * 1600 + 800
        yield start, end
        start = end
    if start < len(audio):
        yield start, len(audio)


class BoundedWhisper:
    def __init__(self, recognizer):
        self.recognizer = recognizer
        self.windows = []

    def transcribe(self, audio, **kwargs):
        ranges = list(bounded_windows(audio))
        self.windows.extend((a // 16, b // 16) for a, b in ranges)
        if len(ranges) <= 1:
            return self.recognizer.transcribe(audio, **kwargs)

        first, last = ranges[0]
        rows, info = self.recognizer.transcribe(audio[first:last], **kwargs)
        # Finish each generator before opening the next one to avoid holding
        # several Whisper input feature arrays at the same time.
        return self._remaining(rows, ranges[1:], audio, kwargs), info

    def _remaining(self, first_rows, ranges, audio, kwargs):
        yield from first_rows
        for start, end in ranges:
            rows, _ = self.recognizer.transcribe(audio[start:end], **kwargs)
            offset = start / 16000
            for row in rows:
                words = (
                    None
                    if row.words is None
                    else [
                        replace(w, start=w.start + offset, end=w.end + offset)
                        for w in row.words
                    ]
                )
                yield replace(
                    row, start=row.start + offset, end=row.end + offset, words=words
                )


def transcribe_in_windows(path, engine, models):
    from app.services.asr import engines

    recognizer = BoundedWhisper(_get_fw_model())
    with patch.object(engines, "_get_fw_model", return_value=recognizer):
        rows = transcribe_upload(str(path), "en", engine, speakers=models)
    return rows, recognizer.windows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models")
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument(
        "--stage",
        choices=("upload", "asr", "diarization", "handoff", "windows"),
        default="upload",
    )
    args = parser.parse_args()

    engine = FasterWhisperEngine()
    with args.results.open("w", encoding="utf8") as output:
        for name, expected_s in (("silence", 2), ("meeting", 1800)):
            path = args.fixtures / (name + ".wav")
            seconds = wav_duration_sec(str(path))
            if seconds != expected_s:
                raise ValueError(f"{name}: unexpected duration {seconds}")

            started = time.monotonic()
            handoffs = []
            windows = []
            if args.stage == "diarization":
                from app.services.asr.diarization import detect

                segments = detect(_read_samples(str(path)), Path(args.models))
                labeled = len(segments)
            elif args.stage == "handoff":
                segments, handoffs = transcribe_with_model_handoff(
                    path, engine, args.models
                )
                labeled = sum(bool(s.speaker) for s in segments)
            elif args.stage == "windows":
                segments, windows = transcribe_in_windows(path, engine, args.models)
                labeled = sum(bool(s.speaker) for s in segments)
            else:
                models = args.models if args.stage == "upload" else ""
                segments = transcribe_upload(str(path), "en", engine, speakers=models)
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

            if args.stage == "windows" and (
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
            }
            output.write(json.dumps(receipt) + "\n")
            output.flush()
            print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
