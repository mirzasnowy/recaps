"""Measure a fixed public 30-minute recording with the CPU memory cap enforced."""

import argparse
import hashlib
import json
import resource
import subprocess
import time
import wave
from pathlib import Path

import numpy as np
from speaker_bench import AMI_MIRROR, download
from speaker_nemotron import MODEL, REVISION, WEIGHT_SHA, Nemotron, prepare_model

SOURCE = f"{AMI_MIRROR}/sdm/EN2002c.Mix-Headset.wav"


def prepare(root):
    prepare_model(root)
    source = download(root, "source.wav", SOURCE)
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-threads",
            "1",
            "-ss",
            "180",
            "-i",
            str(source),
            "-t",
            "1800",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            "-y",
            str(root / "meeting.wav"),
        ],
        check=True,
    )


def measure(root):
    started = time.monotonic()
    with wave.open(str(root / "meeting.wav"), "rb") as audio:
        assert audio.getparams()[:3] == (1, 2, 16000)
        assert audio.getnframes() == 1800 * 16000
        raw = audio.readframes(audio.getnframes())
    signal_sha = hashlib.sha256(raw).hexdigest()
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32)
    samples /= 32768
    del raw
    model = Nemotron(root / "model", "long_ensemble")
    load_seconds = time.monotonic() - started
    before = time.monotonic()
    result = model.run(samples, 16000)
    elapsed = time.monotonic() - before
    turns = result["turns"]
    assert turns and all(0 <= t["start"] < t["end"] <= 1800.1 for t in turns)
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(
        json.dumps(
            {
                "case": "EN2002c",
                "offset_seconds": 180,
                "audio_seconds": 1800,
                "source": SOURCE,
                "signal_sha256": signal_sha,
                "model": MODEL,
                "revision": REVISION,
                "weight_sha256": WEIGHT_SHA,
                "context_profile": "long_ensemble",
                "primary_threshold": 0.45,
                "load_seconds": load_seconds,
                "inference_seconds": elapsed,
                "rtf_inference": elapsed / 1800,
                "rtf_total": (time.monotonic() - started) / 1800,
                "segments": len(turns),
                "speakers": len({t["speaker"] for t in turns}),
                "turns_sha256": hashlib.sha256(
                    json.dumps(turns, sort_keys=True).encode()
                ).hexdigest(),
                "process_peak_kib": usage.ru_maxrss,
                "cpu_user_seconds": usage.ru_utime,
                "cpu_system_seconds": usage.ru_stime,
                "peak_bytes": int((cgroup / "memory.peak").read_text()),
                "memory_limit_bytes": int((cgroup / "memory.max").read_text()),
                "cpu_max": (cgroup / "cpu.max").read_text().split(),
                "memory_events": events,
            },
            indent=2,
        )
    )
    assert not int(events["oom"]) and not int(events["oom_kill"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.root)
    else:
        measure(args.root)


if __name__ == "__main__":
    main()
