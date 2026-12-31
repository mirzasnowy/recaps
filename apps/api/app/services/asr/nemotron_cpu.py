"""Offline entry point for the pinned, optional Nemotron CPU environment."""

import argparse
import hashlib
import json
import wave
from pathlib import Path

MODEL_FILES = {
    "config.json": "dd795ec07ffa09acf18d231aa3fa8642aa5c521760953754e02559a7413b6873",
    "processor_config.json": "91726746788a024a2f0f2f699a6c3667f0d74e6a0e9288fc44fe3018e23af68e",
    "model.safetensors": "c074d86335b3b794f8fa5edc25594558f128bdb3914d27806a3a5a2e44963cb6",
}
RATE = 16000


def supported_activity(probability):
    """Extend only established tracks near a sustained high-confidence region."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d

    high = probability >= 0.45
    core = uniform_filter1d(high.astype(float), 11, axis=0, mode="constant") >= 0.8
    nearby = maximum_filter1d(core, 51, axis=0, mode="constant")
    support = uniform_filter1d(probability, 9, axis=0, mode="constant") >= 0.18
    return high | (nearby & support & (probability >= 0.10))


def infer(path: Path, model_directory: Path, *, rotate: bool,
          recover: bool = False) -> list[list[int]] | dict[str, list[list[int]]]:
    import numpy as np
    import torch
    from scipy.optimize import linear_sum_assignment
    from transformers import AutoModelForAudioFrameClassification, AutoProcessor

    for name, expected in MODEL_FILES.items():
        with (model_directory / name).open("rb") as model_file:
            if hashlib.file_digest(model_file, "sha256").hexdigest() != expected:
                raise ValueError("Unexpected model file")

    with wave.open(str(path), "rb") as source:
        frames = source.getnframes()
        if source.getparams()[:3] != (1, 2, RATE) or not 2 * RATE <= frames <= 1800 * RATE:
            raise ValueError("Expected normalized upload audio")
        samples = np.frombuffer(source.readframes(frames), dtype="<i2").astype(np.float32)
    if len(samples) != frames:
        raise ValueError("Incomplete WAV")
    samples /= 32768
    stop_ms = frames // 16

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    processor = AutoProcessor.from_pretrained(model_directory, local_files_only=True)
    model = AutoModelForAudioFrameClassification.from_pretrained(
        model_directory,
        local_files_only=True,
        dtype=torch.float32,
        attn_implementation="eager",
    ).eval()

    def align(first, alternative):
        if first.shape != alternative.shape:
            raise ValueError("Mismatched activity grids")
        affinity = np.maximum(first - 0.25, 0).T @ np.maximum(alternative - 0.25, 0)
        left, right = linear_sum_assignment(affinity, maximize=True)
        aligned = np.empty_like(alternative)
        aligned[:, left] = alternative[:, right]
        return aligned

    def two_contexts(audio):
        inputs = processor(audio, sampling_rate=RATE, return_tensors="pt")
        cfg = model.config
        original = (cfg.chunk_length, cfg.chunk_right_context)
        with torch.inference_mode():
            try:
                first = model(**inputs).logits.sigmoid()[0].cpu().numpy()
                cfg.chunk_length, cfg.chunk_right_context = 1200, 0
                second = model(**inputs).logits.sigmoid()[0].cpu().numpy()
            finally:
                cfg.chunk_length, cfg.chunk_right_context = original
        if first.ndim != 2 or first.shape[1] != 8 or abs(len(first) * 160 - len(audio)) > 1600:
            raise ValueError("Unexpected activity grid")
        if not np.isfinite(first).all() or not np.isfinite(second).all():
            raise ValueError("Invalid activity scores")
        return (first + align(first, second)) / 2

    activity = two_contexts(samples)
    if rotate:
        # Match the frozen meeting experiment. Ignore both artificial seams.
        split = (frames // 2560) * 1280
        shifted = two_contexts(np.roll(samples, -split))
        shifted = align(activity, np.roll(shifted, split // 160, axis=0))
        clock = np.arange(len(activity))
        edge_distance = np.minimum(clock, len(clock) - 1 - clock)
        distance = np.minimum(np.abs(clock - split // 160), edge_distance)
        weight = (0.5 * np.clip((distance - 50) / 50, 0, 1)).astype(np.float32)[:, None]
        activity = activity * (1 - weight) + shifted * weight

    def intervals(active):
        turns = []
        for speaker, present in enumerate(active.T):
            borders = np.flatnonzero(np.diff(np.r_[False, present, False]))
            for left, right in zip(borders[::2], borders[1::2], strict=True):
                start, end = int(left) * 10, min(int(right) * 10, stop_ms)
                if start < end:
                    turns.append([start, end, speaker])
        return sorted(turns)

    primary = intervals(activity >= 0.45)
    if rotate and recover:
        return {"primary": primary, "supported": intervals(supported_activity(activity))}
    return primary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--rotate", action="store_true")
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    turns = infer(args.audio, args.model, rotate=args.rotate, recover=args.recover)
    args.result.write_text(json.dumps(turns, separators=(",", ":")), encoding="utf8")
