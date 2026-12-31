"""Counterfactual speaker context test. Audio and predictions only at inference."""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly
from speaker_holdout import sha256
from speaker_nemotron import WEIGHT_SHA, Nemotron, align_predictions, decode
from speaker_scores import Turn, check_scorer, score
from speaker_transfer import SPEC, cohort, prepare, references


def prefix(audio, scores):
    """Introduce the least-heard predicted voices first, using clean solo spans."""
    winners = scores.argmax(axis=1)
    second = np.partition(scores, -2, axis=1)[:, -2]
    pieces = []
    for index in np.argsort((scores >= 0.45).sum(axis=0), kind="stable"):
        clean = (winners == index) & (scores[:, index] >= 0.7) & (second < 0.2)
        edges = np.flatnonzero(np.diff(np.r_[False, clean, False]))
        if len(edges) == 0:
            continue
        starts, ends = edges[::2], edges[1::2]
        best = (ends - starts).argmax()
        width = min(160, (ends[best] - starts[best]) // 8 * 8)
        if width < 40:
            continue
        start = (starts[best] + ends[best] - width) // 2
        clip = audio[start * 160 : (start + width) * 160].copy()
        if len(clip) != width * 160:
            continue
        fade = np.linspace(0, 1, 160, dtype=clip.dtype)
        clip[:160] *= fade
        clip[-160:] *= fade[::-1]
        pieces.extend((clip, np.zeros(3840, dtype=clip.dtype)))
    # End on the encoder grid. The control has exactly the same length.
    return np.concatenate([*pieces, np.zeros(6400, dtype=audio.dtype)])


def probabilities(engine, samples):
    import torch

    config = engine.model.config
    original = config.chunk_length, config.chunk_right_context
    features = engine.processor(samples, sampling_rate=16000, return_tensors="pt")
    with torch.inference_mode():
        try:
            first = engine.model(**features).logits.sigmoid()[0].cpu().numpy()
            config.chunk_length, config.chunk_right_context = 1200, 0
            other = engine.model(**features).logits.sigmoid()[0].cpu().numpy()
        finally:
            config.chunk_length, config.chunk_right_context = original
    if (
        first.shape[1] != 8
        or abs(len(first) * 160 - len(samples)) > 1600
        or not np.isfinite(first).all()
        or not np.isfinite(other).all()
    ):
        raise ValueError("Invalid posterior matrix")
    return (first + align_predictions(first, other)) / 2


def predict(audio, infer):
    start = time.monotonic()
    base = infer(audio)
    output = {"control": (decode(base, 0.45), time.monotonic() - start)}
    start = time.monotonic()
    intro = prefix(audio, base)
    overhead = time.monotonic() - start
    for name, pre in (("silence", np.zeros_like(intro)), ("voices", intro)):
        start = time.monotonic()
        more = infer(np.concatenate((pre, audio)))[len(pre) // 160 :]
        paired = (base + align_predictions(base, more)) / 2
        turns = decode(paired, 0.45)
        output[name] = turns, output["control"][1] + overhead + time.monotonic() - start
    # Independent diagnostic. Change both pitch and duration, then restore
    # each posterior at the original frame centers before permutation matching.
    start = time.monotonic()
    slow = infer(resample_poly(audio, 11, 10))
    x = (np.arange(len(base)) + 0.5) * 1.1 - 0.5
    restored = np.stack(
        [np.interp(x, np.arange(len(col)), col) for col in slow.T], axis=1
    )
    turns = decode((base + align_predictions(base, restored)) / 2, 0.45)
    output["stretch"] = turns, output["control"][1] + time.monotonic() - start
    return output, len(intro) // 16


def check():
    check_scorer()
    a = np.repeat(np.asarray([1.0, 2.0], dtype=np.float32), [32000, 12800])
    p = np.zeros((280, 8))
    p[:200, 0], p[200:, 1] = 1, 1
    before = a.copy()
    pre = prefix(a, p)
    assert len(pre) % 1280 == 0 and pre[320] == 2 and pre[-12000] == 1
    assert np.array_equal(a, before)
    p[:, 2] = 0.9
    assert not np.any(prefix(a, p))

    def frames(samples):
        col = int(len(samples) != len(a))
        result = np.zeros((len(samples) // 160, 8))
        result[:, col] = 1.0
        return result

    variants, _ = predict(a, frames)
    assert all(
        v[0] == [{"start": 0, "end": 2.8, "speaker": "0"}] for v in variants.values()
    )


def run(root, part, cases):
    frozen = json.loads(SPEC.read_bytes())["development"]
    engine = Nemotron(root / "model", "long_ensemble")
    rows = []
    for case in cases:
        path = root / (case + ".pcm")
        digest = sha256(path)
        if (case in frozen and digest != frozen[case]) or (
            case not in frozen and digest in frozen.values()
        ):
            raise ValueError("Frozen signal mismatch")
        audio = np.fromfile(path, dtype="<i2").astype(np.float32) / 32768
        stop = len(audio) // 16
        variants, intro = predict(audio, lambda samples: probabilities(engine, samples))
        reference, ref_hash = references(root, case, stop)
        row = {
            "id": case,
            "signal_sha256": digest,
            "reference_sha256": ref_hash,
            "duration_ms": stop,
            "intro_ms": intro,
        }
        for name, (turns, elapsed) in variants.items():
            intervals = [
                Turn(round(t["start"] * 1000), round(t["end"] * 1000), t["speaker"])
                for t in turns
            ]
            row[name] = {
                **score(reference, intervals, stop, speaker_details=True),
                "seconds": elapsed,
                "turns_sha256": hashlib.sha256(
                    json.dumps(turns, sort_keys=True).encode()
                ).hexdigest(),
            }
        rows.append(row)
    cg = Path("/sys/fs/cgroup")
    events = dict(s.split() for s in (cg / "memory.events").read_text().splitlines())
    cpu = (cg / "cpu.max").read_text().split()
    cap = int((cg / "memory.max").read_text())
    if (
        cpu[0] != cpu[1]
        or cap != 2300 * 1024**2
        or int(events["oom"])
        or int(events["oom_kill"])
    ):
        raise ValueError("Invalid resource envelope")
    print(
        json.dumps(
            {
                "part": part,
                "commit": os.environ["SOURCE_SHA"],
                "spec_sha256": sha256(SPEC),
                "model_sha256": WEIGHT_SHA,
                "cpu_max": cpu,
                "memory_limit_bytes": cap,
                "memory_events": events,
                "peak_bytes": int((cg / "memory.peak").read_text()),
                "examples": rows,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "part", choices=("id0", "id1", "id2", "en0", "en1", "en2", "en3", "en4")
    )
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    check()
    i = int(args.part[-1])
    selected = (
        cohort("dev")[i::3] if args.part.startswith("id") else cohort("en0")[i::5]
    )
    if args.prepare:
        prepare(args.root, selected)
    else:
        run(args.root, args.part, selected)
