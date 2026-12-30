"""Measure the existing upload pipeline inside the intended resource limits."""

import argparse
import json
import resource
import time
from pathlib import Path

from app.services.asr.engines import (
    FasterWhisperEngine,
    transcribe_upload,
    wav_duration_sec,
)


def cgroup(name):
    path = Path("/sys/fs/cgroup") / name
    return path.read_text(encoding="ascii").strip() if path.exists() else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models")
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()

    engine = FasterWhisperEngine()
    with args.results.open("w", encoding="utf8") as output:
        for name, expected_s in (("silence", 2), ("meeting", 1800)):
            path = args.fixtures / (name + ".wav")
            seconds = wav_duration_sec(str(path))
            if seconds != expected_s:
                raise ValueError(f"{name}: unexpected duration {seconds}")

            started = time.monotonic()
            segments = transcribe_upload(str(path), "en", engine, speakers=args.models)
            elapsed = time.monotonic() - started
            if name == "silence" and segments:
                raise ValueError("Silence generated transcription")
            if name == "meeting" and not segments:
                raise ValueError("The full meeting produced no transcript")

            receipt = {
                "case": name,
                "audio_seconds": seconds,
                "processing_seconds": elapsed,
                "real_time_factor": elapsed / seconds,
                "segments": len(segments),
                "labeled_segments": sum(bool(s.speaker) for s in segments),
                "process_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "container_memory_limit_bytes": cgroup("memory.max"),
                "container_peak_bytes": cgroup("memory.peak"),
                "cpu_quota": cgroup("cpu.max"),
            }
            output.write(json.dumps(receipt) + "\n")
            output.flush()
            print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
