"""Development-only paired test of bounded low-level speech amplification."""

import argparse
import json
import resource
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d
from speaker_nemotron import Nemotron, align_predictions, decode
from speaker_polyvoice import evaluate

FRAMES = 320


def balance(audio):
    count = len(audio) // FRAMES
    if count < 20:
        return audio
    windows = audio[: count * FRAMES].reshape(count, FRAMES)
    rms = np.sqrt(np.maximum(0, uniform_filter1d(np.mean(windows**2, axis=1), 7)))
    floor = max(0.003, float(np.percentile(rms, 15)) * 2.5)
    audible = rms >= floor
    if audible.sum() < 20:
        return audio
    target = min(0.08, float(np.median(rms[audible])))
    gain = np.ones(count)
    gain[audible] = np.clip(target / rms[audible], 0.8, 2.5)
    gain = uniform_filter1d(gain, 7)
    gain = np.interp(np.arange(len(audio)), FRAMES * np.arange(count), gain)
    scaled = audio * gain.astype(np.float32)
    peak = float(np.max(np.abs(scaled)))
    return scaled * min(1.0, 0.99 / max(peak, 1e-9))


class LevelProbe(Nemotron):
    def run(self, samples, sample_rate):
        import torch

        def probability(signal):
            inputs = self.processor(
                signal, sampling_rate=sample_rate, return_tensors="pt"
            )
            cfg = self.model.config
            original = cfg.chunk_length, cfg.chunk_right_context
            with torch.inference_mode():
                try:
                    regular = self.model(**inputs).logits.sigmoid()[0].cpu().numpy()
                    cfg.chunk_length, cfg.chunk_right_context = 1200, 0
                    wide = self.model(**inputs).logits.sigmoid()[0].cpu().numpy()
                finally:
                    cfg.chunk_length, cfg.chunk_right_context = original
            if (
                regular.ndim != 2
                or regular.shape[1] != 8
                or not (np.isfinite(regular).all() and np.isfinite(wide).all())
            ):
                raise ValueError("Unexpected activity")
            return (regular + align_predictions(regular, wide)) / 2

        baseline = probability(samples)
        balanced = balance(samples)
        alternative = (
            baseline
            if balanced is samples
            else align_predictions(
                baseline,
                probability(balanced),
            )
        )
        return {
            "turns": decode(baseline, 0.45),
            "alternatives": {
                "adjusted": decode(alternative, 0.45),
                "mean": decode((baseline + alternative) / 2, 0.45),
            },
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "cohort", choices=("maleo", "maleo-validation", "maleo-talkshow")
    )
    args = parser.parse_args()
    silent = np.zeros(16000, dtype=np.float32)
    assert balance(silent) is silent
    # A quiet voiced portion should gain level without promoting silence.
    tone = np.sin(np.arange(16000) * 0.05).astype(np.float32)
    signal = np.concatenate((silent, tone * 0.012, tone * 0.12, tone * 0.12))
    adjusted = balance(signal)
    assert np.isfinite(adjusted).all() and np.max(np.abs(adjusted)) <= 0.99
    assert np.max(np.abs(adjusted[20000:27000])) > 0.02
    assert not np.any(adjusted[:12000])
    engine = LevelProbe(args.root / "model", "long_ensemble")
    rows = evaluate(engine, args.root / "samples", "nemotron")
    count = {"maleo": 28, "maleo-validation": 17, "maleo-talkshow": 20}[args.cohort]
    if len(rows) != count or len({row["signal_sha256"] for row in rows}) != count:
        raise ValueError("Unexpected development partition")
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    cpu = (cgroup / "cpu.max").read_text().split()
    limit = int((cgroup / "memory.max").read_text())
    if (
        cpu[0] != cpu[1]
        or limit != 2300 * 1024**2
        or any(int(events[k]) for k in ("oom", "oom_kill"))
    ):
        raise ValueError("Resource limits violated")
    print(
        json.dumps(
            {
                "cohort": args.cohort,
                "examples": rows,
                "cpu_max": cpu,
                "memory_limit": limit,
                "peak_bytes": int((cgroup / "memory.peak").read_text()),
                "memory_events": events,
                "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        )
    )


if __name__ == "__main__":
    main()
