"""Predeclared paired transfer test. No reference enters the predictor."""

import argparse
import hashlib
import json
import os
import re
import resource
import time
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from speaker_bench import download, read_audio, read_rttm
from speaker_holdout import sha256
from speaker_maleo import SOURCE
from speaker_nemotron import (
    REVISION,
    WEIGHT_SHA,
    Nemotron,
    align_predictions,
    decode,
    prepare_model,
)
from speaker_scores import Turn, check_scorer, score

SPEC = Path(__file__).with_name("speaker-transfer-v1.json")
NS_REV = "ba8fd0f034ce185fe4d24f47e53b4b8194795f07"
NS = f"https://huggingface.co/datasets/microsoft/NOTSOFAR/resolve/{NS_REV}/benchmark-datasets/eval_set/240825.1_eval_full_with_GT/MTG"


def cohort(part):
    spec = json.loads(SPEC.read_text())
    dev, other, meetings = map(
        list, (spec["development"], spec["maleo_test"], spec["notsofar_test"])
    )
    combined = dev + other + meetings
    if (len(dev), len(other), len(meetings), len(set(combined))) != (65, 45, 50, 160):
        raise ValueError("Incomplete or overlapping source lists")
    if any(
        not re.fullmatch(r"(?:POD|TSH|ENT|MVD)_[0-9]{3}|MTG_[0-9]{5}", c)
        for c in combined
    ):
        raise ValueError("Unexpected source ID")
    if part == "dev":
        return dev
    if part == "id":
        return other
    return meetings[int(part[-1]) :: 5]


def prepare(root, cases, *, model_cache=True):
    if model_cache:
        prepare_model(root)
    with TemporaryDirectory() as tmp:
        for case in cases:
            if case.startswith("MTG_"):
                url = f"{NS}/{case}"
                devices = json.loads(
                    download(
                        Path(tmp), case + ".json", url + "/devices.json"
                    ).read_bytes()
                )
                channels = sorted(
                    d["wav_file_names"]
                    for d in devices
                    if not d["is_mc"]
                    and not d["is_close_talk"]
                    and d["channels_num"] == 1
                )
                if not channels or not re.fullmatch(
                    r"sc_[a-zA-Z0-9_-]+/ch[0-9]+\.wav", channels[0]
                ):
                    raise ValueError(f"Missing mono far field device for {case}")
                audio_uri = f"{url}/{channels[0]}"
                (root / (case + ".channel")).write_text(channels[0])
                download(root, case + ".json", url + "/gt_transcription.json")
            else:
                audio_uri = f"{SOURCE}/AUDIO/{case}.wav"
                download(root, case + ".rttm", f"{SOURCE}/RTTM_REF/{case}.rttm")
            wav = download(Path(tmp), case + ".wav", audio_uri)
            with wave.open(str(wav), "rb") as stream:
                duration = stream.getnframes() / stream.getframerate()
            if not 2 <= duration <= 1800:
                raise ValueError(f"Unsupported duration for {case}")
            pcm = read_audio(wav, 1800)[:, 0]
            if abs(len(pcm) / 16000 - duration) > 0.01:
                raise ValueError("Truncated audio")
            (root / (case + ".pcm")).write_bytes(pcm.tobytes())
            wav.unlink()


def references(root, case, stop):
    if not case.startswith("MTG_"):
        path = root / (case + ".rttm")
        return read_rttm(path), sha256(path)
    path = root / (case + ".json")
    turns = []
    for row in json.loads(path.read_bytes()):
        start, end = (
            round(1000 * float(row[key])) for key in ("start_time", "end_time")
        )
        if start < 0 or end <= start or end > stop + 100:
            raise ValueError(f"Invalid reference time in {case}")
        turns.append(Turn(start, min(end, stop), str(row["speaker_id"])))
    return turns, sha256(path)


def predict(engine, samples):
    import torch

    def passes(audio):
        config = engine.model.config
        original = config.chunk_length, config.chunk_right_context
        features = engine.processor(audio, sampling_rate=16000, return_tensors="pt")
        with torch.inference_mode():
            try:
                first = engine.model(**features).logits.sigmoid()[0].cpu().numpy()
                config.chunk_length, config.chunk_right_context = 1200, 0
                second = engine.model(**features).logits.sigmoid()[0].cpu().numpy()
            finally:
                config.chunk_length, config.chunk_right_context = original
        if (
            first.shape[1] != 8
            or abs(first.shape[0] * 160 - len(audio)) > 1600
            or not np.isfinite(first).all()
            or not np.isfinite(second).all()
        ):
            raise ValueError("Invalid activity matrix")
        return (first + align_predictions(first, second)) / 2

    before = time.monotonic()
    base = passes(samples)
    baseline = decode(base, 0.45)
    timing = time.monotonic() - before
    # Rotate by a whole number of 80 ms encoder frames. Give voices arriving
    # late a chance to occupy an early slot, then restore the original clock.
    split = (len(samples) // 2560) * 1280
    shifted = passes(np.roll(samples, -split))
    shifted = np.roll(shifted, split // 160, axis=0)
    shifted = align_predictions(base, shifted)
    # Ignore artificial joins at the two cut points.
    frames = np.arange(len(base))
    distance = np.minimum(
        np.abs(frames - split // 160), np.minimum(frames, len(base) - 1 - frames)
    )
    weight = (0.5 * np.clip((distance - 50) / 50, 0, 1)).astype(np.float32)[:, None]
    result = decode(base * (1 - weight) + shifted * weight, 0.45)
    return (baseline, result), (timing, time.monotonic() - before)


def measure(root, part, cases):
    check_scorer()
    spec = json.loads(SPEC.read_bytes())
    model = Nemotron(root / "model", "long_ensemble")
    rows = []
    for case in cases:
        raw = (root / (case + ".pcm")).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if part == "dev":
            if spec["development"][case] != digest:
                raise ValueError("Development signal differs from frozen input")
        elif digest in spec["development"].values():
            raise ValueError("Test audio reused from development")
        audio = np.frombuffer(raw, dtype="<i2").astype(np.float32)
        audio /= 32768
        del raw
        stop = len(audio) // 16
        outputs, times = predict(model, audio)
        reference, ref_hash = references(root, case, stop)
        if not reference:
            raise ValueError("Missing annotations")
        row = {
            "id": case,
            "signal_sha256": digest,
            "reference_sha256": ref_hash,
            "duration_ms": stop,
            "channel": (root / (case + ".channel")).read_text()
            if case.startswith("MTG_")
            else "source",
        }
        for name, turns, elapsed in zip(
            ("control", "candidate"), outputs, times, strict=True
        ):
            intervals = [
                Turn(
                    round(t["start"] * 1000), round(t["end"] * 1000), str(t["speaker"])
                )
                for t in turns
            ]
            row[name] = {
                **score(reference, intervals, stop),
                "seconds": elapsed,
                "turns_sha256": hashlib.sha256(
                    json.dumps(turns, sort_keys=True).encode()
                ).hexdigest(),
            }
        rows.append(row)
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
        raise ValueError("Resource constraints failed")
    print(
        json.dumps(
            {
                "part": part,
                "commit": os.environ["SOURCE_SHA"],
                "spec_sha256": sha256(SPEC),
                "script_sha256": sha256(Path(__file__)),
                "model_sha256": WEIGHT_SHA,
                "revision": REVISION,
                "config_sha256": sha256(root / "model/config.json"),
                "cpu_max": cpu,
                "memory_limit_bytes": limit,
                "memory_events": events,
                "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "peak_bytes": int((cgroup / "memory.peak").read_text()),
                "examples": rows,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "part", choices=("dev", "id", "en0", "en1", "en2", "en3", "en4")
    )
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    selection = cohort(args.part)
    if args.prepare:
        prepare(args.root, selection)
    else:
        measure(args.root, args.part, selection)
