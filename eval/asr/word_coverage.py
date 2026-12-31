"""Compare distant-mic speech recovery with paired word activity diagnostics."""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import speaker_transfer
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.optimize import linear_sum_assignment
from speaker_confirmation import cases
from speaker_holdout import sha256
from speaker_nemotron import WEIGHT_SHA, Nemotron, decode
from speaker_scores import Turn, check_scorer, score


def recover(probability):
    """Recover a supported dip without admitting a new track or crossing a long pause."""
    high = probability >= 0.45
    core = uniform_filter1d(high.astype(float), 11, axis=0, mode="constant") >= 0.8
    nearby = maximum_filter1d(core, 51, axis=0, mode="constant")
    support = uniform_filter1d(probability, 9, axis=0, mode="constant") >= 0.18
    return high | (nearby & support & (probability >= 0.10))


def infer(engine, samples):
    observed = []

    def tap(p, threshold):
        observed.append(p)
        return decode(p, threshold)

    with patch.object(speaker_transfer, "decode", tap):
        (_, control), (_, seconds) = speaker_transfer.predict(engine, samples)
    if len(observed) != 2:
        raise ValueError("Unexpected baseline passes")
    p = observed[-1]
    start = time.monotonic()
    recovered = recover(p)
    candidate = decode(recovered, 0.5)
    total = seconds + time.monotonic() - start
    return {
        "control": (control, seconds, p >= 0.45),
        "supported": (candidate, total, recovered),
        "low": (decode(p, 0.25), None, p >= 0.25),
    }


def masks(root, case, reference, length):
    names = {name: i for i, name in enumerate(sorted({t.speaker for t in reference}))}
    segments = np.zeros((length, len(names)), dtype=bool)
    words = np.zeros_like(segments)

    def mark(grid, start, end, owner):
        a, b = (
            max(0, int(np.ceil((start - 5) / 10))),
            min(length, int(np.ceil((end - 5) / 10))),
        )
        if b > a:
            grid[a:b, names[owner]] = True

    for turn in reference:
        mark(segments, turn.start, turn.end, turn.speaker)
    for row in json.loads((root / (case + ".json")).read_bytes()):
        for word, a, b in row["word_timing"]:
            if str(word).strip() and float(b) > float(a):
                mark(words, 1000 * float(a), 1000 * float(b), str(row["speaker_id"]))
    if not words.any():
        raise ValueError("Missing reference word timings")
    return segments, words


def audit_frames(predicted, segments, words):
    # One global permutation computed on full segments, independent of the
    # word mask. Report unpaired tracks and unpaired reference speakers too.
    size = max(predicted.shape[1], segments.shape[1])
    padded = [
        np.pad(x, ((0, 0), (0, size - x.shape[1])))
        for x in (segments, words, predicted)
    ]
    ref, spoken, output = padded
    _, cols = linear_sum_assignment(ref.astype(float).T @ output, maximize=True)
    hyp = output[:, cols]
    active = spoken & ref
    extra = hyp & ~ref
    missed = ref & ~hyp
    overlap = ref.sum(axis=1, keepdims=True) > 1

    def count(x):
        return int(np.count_nonzero(x))

    return {
        "word_frames": count(active),
        "missing_on_word": count(active & missed),
        "missing_between_words": count(missed & ~spoken),
        "between_frames": count(ref & ~spoken),
        "word_frames_outside_segments": count(spoken & ~ref),
        "word_overlap": count(active & overlap),
        "missing_overlap": count(active & overlap & missed),
        "extra": count(extra),
        "extra_on_solo_word": count(
            extra & (active.any(axis=1, keepdims=True) & ~overlap)
        ),
        "solo_word_frames": count(active & ~overlap),
        "solo_unambiguous": count(
            active & ~overlap & hyp & (hyp.sum(axis=1, keepdims=True) == 1)
        ),
    }


def check():
    check_scorer()
    p = np.zeros((100, 8), dtype=float)
    p[10:40, 0], p[40:60, 0], p[60:, 0] = 0.9, 0.2, 0.0
    p[:, 1] = 0.35
    q = recover(p)
    assert q[46, 0] and not q[61:, 0].any() and not q[:, 1:].any()
    truth = p[:, :2] >= 0.45
    x = audit_frames(truth[:, ::-1], truth, truth)
    assert x["solo_unambiguous"] == 30 and not x["extra"]
    truth[25:45, 1] = True
    y = audit_frames(p[:, :1] >= 0.45, truth, truth)
    assert y["missing_overlap"] == 15 and y["missing_on_word"] == 20


def run(root, selected):
    engine = Nemotron(root / "model", "long_ensemble")
    rows = []
    for case in selected:
        path = root / (case + ".pcm")
        samples = np.fromfile(path, dtype="<i2").astype(np.float32) / 32768
        stop = len(samples) // 16
        variants = infer(engine, samples)
        reference, ref_sha = speaker_transfer.references(root, case, stop)
        segments, words = masks(root, case, reference, len(variants["control"][2]))
        row = {
            "id": case,
            "signal_sha256": sha256(path),
            "reference_sha256": ref_sha,
            "duration_ms": stop,
        }
        for name, (turns, elapsed, grid) in variants.items():
            timed = [
                Turn(round(t["start"] * 1000), round(t["end"] * 1000), t["speaker"])
                for t in turns
            ]
            row[name] = {
                **score(reference, timed, stop),
                "seconds": elapsed,
                "turns_sha256": hashlib.sha256(
                    json.dumps(turns, sort_keys=True).encode()
                ).hexdigest(),
                "frames": audit_frames(grid, segments, words),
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
        raise ValueError("Resource constraints failed")
    print(
        json.dumps(
            {
                "commit": os.environ["SOURCE_SHA"],
                "model_sha256": WEIGHT_SHA,
                "cpu_max": cpu,
                "memory_limit_bytes": cap,
                "peak_bytes": int((cg / "memory.peak").read_text()),
                "events": events,
                "examples": rows,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("part", choices=[f"check{i}" for i in range(5)])
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    check()
    selection = cases(int(args.part[-1]))
    if args.prepare:
        speaker_transfer.prepare(args.root, selection)
    else:
        run(args.root, selection)
