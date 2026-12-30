"""Calibrate voice activity only on development recordings, never on test labels."""

import argparse
import hashlib
import json
import os
import resource
import time
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.optimize import linear_sum_assignment, minimize
from scipy.special import expit
from speaker_holdout import sha256
from speaker_nemotron import WEIGHT_SHA, Nemotron, align_predictions, decode
from speaker_scores import Turn, score
from speaker_transfer import SPEC, cohort, prepare, references

FROZEN_TEST = [
    "MTG_32003",
    "MTG_32006",
    "MTG_32021",
    "MTG_32025",
    "MTG_32030",
    "MTG_32046",
    "MTG_32050",
    "MTG_32055",
    "MTG_32063",
    "MTG_32067",
    "MTG_32072",
    "MTG_32075",
    "MTG_32085",
    "MTG_32090",
    "MTG_32093",
    "MTG_32102",
    "MTG_32107",
    "MTG_32110",
    "MTG_32181",
    "MTG_32186",
    "MTG_32190",
    "MTG_32254",
    "MTG_32257",
    "MTG_32265",
    "MTG_32313",
    "MTG_32316",
    "MTG_32322",
    "MTG_32333",
    "MTG_32336",
    "MTG_32342",
]
FOLDS = 5


def fold(case):
    return int(hashlib.sha256(case.encode()).hexdigest(), 16) % FOLDS


def identities():
    dev = cohort("dev")
    v1 = json.loads(SPEC.read_bytes())
    if len(set(FROZEN_TEST)) != 30 or set(FROZEN_TEST).intersection(
        dev + v1["notsofar_test"] + v1["maleo_test"]
    ):
        raise ValueError("Reused test session")
    return dev


def probabilities(engine, audio):
    import torch

    cfg = engine.model.config
    original = cfg.chunk_length, cfg.chunk_right_context
    inputs = engine.processor(audio, sampling_rate=16000, return_tensors="pt")
    with torch.inference_mode():
        try:
            a = engine.model(**inputs).logits.sigmoid()[0].cpu().numpy()
            cfg.chunk_length, cfg.chunk_right_context = 1200, 0
            b = engine.model(**inputs).logits.sigmoid()[0].cpu().numpy()
        finally:
            cfg.chunk_length, cfg.chunk_right_context = original
    if (
        a.shape[1] != 8
        or abs(len(a) * 160 - len(audio)) > 1600
        or not np.isfinite(a).all()
        or not np.isfinite(b).all()
    ):
        raise ValueError("Unexpected network output")
    return a, align_predictions(a, b)


def features(a, b):
    """One shared logistic model across slots; no source IDs or oracle counts."""
    mean = (a + b) / 2
    top = np.partition(mean, -2, axis=1)[:, -2:]
    rival = np.where(mean == top[:, 1:], top[:, :1], top[:, 1:])
    smooth = uniform_filter1d(mean, 31, axis=0, mode="nearest")
    long = uniform_filter1d(mean, 151, axis=0, mode="nearest")
    p = mean.clip(0.001, 0.999)
    return np.stack(
        [
            np.ones_like(mean),
            np.log(p / (1 - p)),
            mean,
            abs(a - b),
            a - b,
            rival,
            mean * rival,
            smooth,
            long,
            mean - smooth,
            mean * (1 - mean),
            smooth * rival,
        ],
        axis=-1,
    )


def supervision(mean, reference):
    # Training-only alignment. Positive activity on a reference track is mapped
    # to at most one output slot using full-recording posterior mass.
    names = sorted({turn.speaker for turn in reference})
    mask = np.zeros((len(mean), len(names)), dtype=np.float32)
    for turn in reference:
        start = max(0, (turn.start + 4) // 10)
        end = min(len(mean), (turn.end + 4) // 10)
        mask[start:end, names.index(turn.speaker)] = 1
    rows, cols = linear_sum_assignment(mask.T @ mean, maximize=True)
    targets = np.zeros_like(mean)
    targets[:, cols] = mask[:, rows]
    return targets


def fit(training):
    x = np.concatenate([item[0] for item in training]).astype(np.float64)
    y = np.concatenate([item[1] for item in training]).astype(np.float64)

    def objective(weights):
        logits = x @ weights
        loss = np.logaddexp(0, logits).sum() - y @ logits
        grad = x.T @ (expit(logits) - y)
        return loss + 0.5 * (weights[1:] @ weights[1:]), grad + np.r_[0, weights[1:]]

    result = minimize(
        objective,
        np.zeros(x.shape[1]),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 400, "ftol": 1e-10},
    )
    if not result.success or not np.isfinite(result.x).all():
        raise ValueError("Calibration did not converge")
    return result.x


def measure(case, duration, a, b, weights, elapsed, digest, ref, ref_hash):
    mean = (a + b) / 2
    before = time.monotonic()
    control = decode(mean, 0.45)
    baseline = elapsed + time.monotonic() - before
    before = time.monotonic()
    logits = features(a, b) @ weights.astype(np.float32)
    candidate = decode(logits, 0)
    latency = elapsed + time.monotonic() - before
    output = {
        "id": case,
        "duration_ms": duration,
        "signal_sha256": digest,
        "reference_sha256": ref_hash,
        "channel": "source",
        "fold": fold(case) if case not in FROZEN_TEST else None,
    }
    for name, turns, seconds in (
        ("control", control, baseline),
        ("candidate", candidate, latency),
    ):
        hyp = [
            Turn(round(t["start"] * 1000), round(t["end"] * 1000), t["speaker"])
            for t in turns
        ]
        output[name] = {**score(ref, hyp, duration), "seconds": seconds}
    return output


def load_signal(root, case, engine):
    path = root / (case + ".pcm")
    digest = sha256(path)
    audio = np.fromfile(path, dtype="<i2").astype(np.float32)
    audio /= 32768
    before = time.monotonic()
    a, b = probabilities(engine, audio)
    elapsed = time.monotonic() - before
    return len(audio) // 16, a, b, elapsed, digest


def develop(root, engine, dev):
    expected = json.loads(SPEC.read_bytes())["development"]
    data, training = {}, {}
    for case in dev:
        duration, a, b, elapsed, digest = load_signal(root, case, engine)
        if expected[case] != digest:
            raise ValueError("Development input changed")
        ref, ref_hash = references(root, case, duration)
        data[case] = duration, a, b, elapsed, digest, ref, ref_hash
        x = features(a, b)[::8].copy()
        y = supervision((a + b) / 2, ref)[::8].copy()
        training[case] = x.reshape(-1, x.shape[-1]), y.ravel()
    rows = []
    for index in range(FOLDS):
        train = [case for case in dev if fold(case) != index]
        held = [case for case in dev if fold(case) == index]
        if not train or not held or set(train) & set(held):
            raise ValueError("Bad recording split")
        weights = fit([training[c] for c in train])
        for case in held:
            duration, a, b, elapsed, digest, ref, ref_hash = data[case]
            rows.append(
                measure(case, duration, a, b, weights, elapsed, digest, ref, ref_hash)
            )
    final = fit(list(training.values()))
    return rows, final


def evaluate(root, engine, cases, trained):
    dev = json.loads(SPEC.read_bytes())["development"]
    weights = np.array(trained["weights"])
    if (
        trained["part"] != "dev"
        or trained["commit"] != os.environ["SOURCE_SHA"]
        or trained["script_sha256"] != sha256(Path(__file__))
        or {r["id"]: r["signal_sha256"] for r in trained["examples"]} != dev
        or weights.shape != (12,)
        or not np.isfinite(weights).all()
    ):
        raise ValueError("Missing frozen development fit")
    rows = []
    for case in cases:
        duration, a, b, elapsed, digest = load_signal(root, case, engine)
        if digest in dev.values():
            raise ValueError("Audio leakage")
        ref, ref_hash = references(root, case, duration)
        row = measure(case, duration, a, b, weights, elapsed, digest, ref, ref_hash)
        row["channel"] = (root / (case + ".channel")).read_text()
        rows.append(row)
    return rows, weights


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "part", choices=("dev", "en0", "en1", "en2", "en3", "en4", "en5")
    )
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    dev = identities()
    cases = dev if args.part == "dev" else FROZEN_TEST[int(args.part[-1]) :: 6]
    if args.prepare:
        prepare(args.root, cases)
        return
    model = Nemotron(args.root / "model", "long_ensemble")
    if args.part == "dev":
        rows, weights = develop(args.root, model, dev)
    else:
        rows, weights = evaluate(
            args.root, model, cases, json.loads((args.root / "fit.json").read_bytes())
        )
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    cpu = (cgroup / "cpu.max").read_text().split()
    limit = int((cgroup / "memory.max").read_text())
    if (
        cpu[0] != cpu[1]
        or limit != 2300 * 1024**2
        or int(events["oom"])
        or int(events["oom_kill"])
    ):
        raise ValueError("Resource guard failed")
    print(
        json.dumps(
            {
                "part": args.part,
                "commit": os.environ["SOURCE_SHA"],
                "script_sha256": sha256(Path(__file__)),
                "model_sha256": WEIGHT_SHA,
                "spec_sha256": sha256(SPEC),
                "weights": weights.tolist(),
                "examples": rows,
                "cpu_max": cpu,
                "memory_limit_bytes": limit,
                "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "memory_events": events,
                "peak_bytes": int((cgroup / "memory.peak").read_text()),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
