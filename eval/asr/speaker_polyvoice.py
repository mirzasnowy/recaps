"""Evaluate the pinned Polyvoice CPU pipeline on the same prepared Maleo audio."""

import argparse
import hashlib
import json
import time
import wave
from pathlib import Path

import numpy as np
from speaker_bench import RATE, read_rttm
from speaker_scores import Turn, check_scorer, score


def evaluate(pipeline, samples, model_name="polyvoice", *, retain_turns=False):
    rows = []
    for annotation in sorted(samples.glob("*.rttm")):
        with wave.open(str(annotation.with_suffix(".wav")), "rb") as audio:
            if audio.getparams()[:3] != (1, 2, RATE):
                raise ValueError(
                    f"Expected mono 16-bit PCM at {RATE} Hz: {annotation.stem}"
                )
            raw = audio.readframes(audio.getnframes())
        pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        stop = len(pcm) // (RATE // 1000)
        reference = read_rttm(annotation)
        before = time.monotonic()
        result = pipeline.run(pcm, sample_rate=RATE)
        elapsed = time.monotonic() - before
        turns = [
            Turn(round(t["start"] * 1000), round(t["end"] * 1000), str(t["speaker"]))
            for t in result["turns"]
        ]
        rows.append(
            {
                "id": annotation.stem,
                "signal_sha256": hashlib.sha256(raw).hexdigest(),
                "reference_sha256": hashlib.sha256(annotation.read_bytes()).hexdigest(),
                "duration_ms": stop,
                model_name: {
                    **score(reference, turns, stop, speaker_details=True),
                    "time_s": elapsed,
                },
            }
        )
        if result.get("alternatives"):
            rows[-1][f"{model_name}_alternatives"] = {
                name: {
                    **score(
                        reference,
                        [
                            Turn(
                                round(t["start"] * 1000),
                                round(t["end"] * 1000),
                                str(t["speaker"]),
                            )
                            for t in alternative
                        ],
                        stop,
                        speaker_details=True,
                    ),
                    "time_s": elapsed,
                }
                for name, alternative in result["alternatives"].items()
            }
        if retain_turns:
            rows[-1]["prediction_turns"] = {
                model_name: result["turns"],
                **{
                    f"{model_name}_{name}": turns
                    for name, turns in result.get("alternatives", {}).items()
                },
            }
    return rows


def main():
    from polyvoice import Pipeline

    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--expected", type=int, required=True)
    parser.add_argument("--clusterer", choices=("vbx", "ahc"), required=True)
    args = parser.parse_args()
    check_scorer()
    pipeline = Pipeline.balanced(
        models_cache=str(args.models), clusterer=args.clusterer
    )
    rows = evaluate(pipeline, args.samples)
    if (
        len(rows) != args.expected
        or len({r["signal_sha256"] for r in rows}) != args.expected
    ):
        raise ValueError("The Maleo cohort is incomplete or contains duplicate audio")
    cgroup = Path("/sys/fs/cgroup")
    memory_events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    peak = int((cgroup / "memory.peak").read_text())
    cap = int((cgroup / "memory.max").read_text())
    cpu_quota, cpu_period = (cgroup / "cpu.max").read_text().split()
    print(
        json.dumps(
            {
                "model": f"polyvoice==1.0.0 balanced {args.clusterer}",
                "container_peak_bytes": peak,
                "container_cap_bytes": cap,
                "memory_events": memory_events,
                "cpu_max": [cpu_quota, cpu_period],
                "examples": rows,
            },
            indent=2,
        )
    )
    if (
        cap != 2300 * 1024 * 1024
        or cpu_quota != cpu_period
        or any(int(memory_events[event]) for event in ("oom", "oom_kill"))
    ):
        raise SystemExit("The run did not meet the CPU and memory constraints")


if __name__ == "__main__":
    main()
