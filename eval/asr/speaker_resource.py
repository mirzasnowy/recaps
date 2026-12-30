"""Measure the existing upload pipeline inside the intended resource limits."""

import argparse
import hashlib
import json
import resource
import time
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models")
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument(
        "--stage", choices=("upload", "asr", "diarization", "handoff"), default="upload"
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
            if args.stage == "diarization":
                from app.services.asr.diarization import detect

                segments = detect(_read_samples(str(path)), Path(args.models))
                labeled = len(segments)
            elif args.stage == "handoff":
                segments, handoffs = transcribe_with_model_handoff(
                    path, engine, args.models
                )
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
            }
            output.write(json.dumps(receipt) + "\n")
            output.flush()
            print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
