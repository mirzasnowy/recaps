"""Verify cached residual speaker proposals with independent voice embeddings."""

import argparse
import hashlib
import json
import resource
import time
import wave
from collections import Counter
from pathlib import Path

from speaker_consensus_replay import records, recover, spans

WEIGHT_SHA = "6928c40c3b5c695352998c261cb6f2250c4e52a991e324c0f63c2e10fe7c31f8"
BASES = {
    "short": {"min_solo": 500},
    "supported": {"min_solo": 1000, "max_duration": None},
}


def inputs(row, control):
    first = [
        (round(t["start"] * 1000), round(t["end"] * 1000), str(t["speaker"]))
        for t in row["prediction_turns"]["nemotron"]
    ]
    other = [(a, b, str(s)) for a, b, s in control["prediction_turns"]["linked_global"]]
    return first, other


def prepare(primary, secondary, destination):
    from tempfile import TemporaryDirectory

    from speaker_bench import download, read_audio
    from speaker_maleo import SOURCE

    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        for case, row in sorted(primary.items()):
            first, other = inputs(row, secondary[case])
            if not any(
                recover(first, other, **settings)[1] for settings in BASES.values()
            ):
                continue
            audio = download(Path(tmp), case + ".wav", f"{SOURCE}/AUDIO/{case}.wav")
            raw = read_audio(audio, 90)[:, 0].tobytes()
            if hashlib.sha256(raw).hexdigest() != row["signal_sha256"]:
                raise ValueError(
                    "Normalized audio differs from cached prediction input"
                )
            with wave.open(str(destination / (case + ".wav")), "wb") as target:
                target.setparams((1, 2, 16000, 0, "NONE", "PCM"))
                target.writeframes(raw)


def vector(extractor, pcm, regions, minimum):
    import numpy as np

    merged = []
    for start, end in sorted(regions):
        if merged and merged[-1][1] == start:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    clips = [
        pcm[a * 16 : min(b, a + 4800) * 16]
        for a, b in sorted(merged, key=lambda item: item[1] - item[0], reverse=True)[:4]
        if b - a >= 200
    ]
    if not clips or sum(map(len, clips)) < minimum * 16:
        return None
    signal = np.concatenate(clips)[: 16000 * 8]
    stream = extractor.create_stream()
    stream.accept_waveform(16000, signal)
    stream.input_finished()
    if not extractor.is_ready(stream):
        return None
    value = np.asarray(extractor.compute(stream), dtype=np.float32)
    norm = np.linalg.norm(value)
    if not np.isfinite(value).all() or not np.isfinite(norm) or norm <= 0:
        return None
    return value / norm


def verify(extractor, pcm, primary, secondary, proposals):
    # Exclude all proposed voices from primary enrollment. A merged voice must
    # not enroll itself and then be rejected as the already established voice.
    main_regions = {label: [] for _, _, label in primary}
    other_regions = {label: [] for label in proposals}
    joint = Counter()
    for start, end, first, other in spans(primary, secondary):
        for label in other & proposals:
            for main in first:
                joint[main, label] += end - start
        if len(other) == 1:
            label = next(iter(other))
            if label in other_regions:
                other_regions[label].append((start, end))
            elif len(first) == 1:
                main_regions[next(iter(first))].append((start, end))
    anchors = {
        label: vector(extractor, pcm, regions, 1000)
        for label, regions in main_regions.items()
    }
    valid = {label: anchor for label, anchor in anchors.items() if anchor is not None}
    complete = bool(anchors) and len(valid) == len(anchors)
    result, available = {}, {}
    for label, regions in other_regions.items():
        voice = vector(extractor, pcm, regions, 500)
        dominant = max(main_regions, key=lambda main: (joint[main, label], main))
        supported = len(valid) >= 2 and dominant in valid and voice is not None
        similarity = (
            max(float(voice @ anchor) for anchor in valid.values())
            if valid and voice is not None
            else None
        )
        available[label] = similarity if supported else None
        result[label] = similarity if complete else None
    return result, available, {"total": len(anchors), "enrolled": len(valid)}


def main():
    import numpy as np
    import sherpa_onnx as so
    from speaker_activity_replay import check_activity, predictions
    from speaker_bench import read_rttm
    from speaker_scores import Turn, check_scorer, score

    parser = argparse.ArgumentParser()
    parser.add_argument("primary", type=Path)
    parser.add_argument("secondary", type=Path)
    parser.add_argument("references", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    primary, primary_hashes = records(args.primary, "nemotron-probe.json")
    secondary, secondary_hashes = records(args.secondary, "sortformer-probe.json")
    if set(primary) != set(secondary):
        raise ValueError("Unmatched input cases")
    for case, row in primary.items():
        for field in ("duration_ms", "signal_sha256"):
            if row[field] != secondary[case][field]:
                raise ValueError("Mismatched cached model audio")
    if args.prepare:
        prepare(primary, secondary, args.samples)
        return
    with args.model.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != WEIGHT_SHA:
            raise ValueError("Voice model checksum mismatch")
    extractor = so.SpeakerEmbeddingExtractor(
        so.SpeakerEmbeddingExtractorConfig(model=str(args.model), num_threads=1)
    )
    check_scorer()
    check_activity()
    examples = []
    for case, row in sorted(primary.items()):
        first, other = inputs(row, secondary[case])
        proposals = set().union(
            *(set(recover(first, other, **settings)[1]) for settings in BASES.values())
        )
        before = time.monotonic()
        if proposals:
            with wave.open(str(args.samples / (case + ".wav")), "rb") as audio:
                if audio.getparams()[:3] != (1, 2, 16000):
                    raise ValueError("Unexpected audio format")
                raw = audio.readframes(audio.getnframes())
            if hashlib.sha256(raw).hexdigest() != row["signal_sha256"]:
                raise ValueError("Embedding input PCM differs from predictions")
            pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
            similarities, available, coverage = verify(
                extractor, pcm, first, other, proposals
            )
        else:
            similarities, available, coverage = {}, {}, {}
        outputs = {"primary": first}
        for name, settings in BASES.items():
            for threshold in (0.45, 0.60):
                accepted = {
                    label
                    for label, value in similarities.items()
                    if value is not None and value < threshold
                }
                outputs[f"{name}_{threshold}"] = recover(
                    first, other, allowed_tracks=accepted, **settings
                )[0]
                allowed = {
                    label
                    for label, value in available.items()
                    if value is not None and value < threshold
                }
                outputs[f"{name}_available_{threshold}"] = recover(
                    first, other, allowed_tracks=allowed, **settings
                )[0]
        outputs.update(predictions(row))
        elapsed = time.monotonic() - before
        refpath = args.references / (case + ".rttm")
        if hashlib.sha256(refpath.read_bytes()).hexdigest() != row["reference_sha256"]:
            raise ValueError("Human reference changed")
        reference = read_rttm(refpath)
        scores = {
            name: score(
                reference,
                [Turn(*turn) for turn in turns],
                row["duration_ms"],
                speaker_details=True,
            )
            for name, turns in outputs.items()
        }
        for field in (
            "speaker_ms",
            "miss_ms",
            "fa_ms",
            "conf_ms",
            "hyp",
            "short_found",
        ):
            if scores["primary"][field] != row["nemotron"][field]:
                raise ValueError("Primary score parity failed")
        examples.append(
            {
                "id": case,
                "signal_sha256": row["signal_sha256"],
                "reference_sha256": row["reference_sha256"],
                "duration_ms": row["duration_ms"],
                "scores": scores,
                "maximum_voice_similarity": similarities,
                "available_voice_similarity": available,
                "anchor_coverage": coverage,
                "verification_seconds": elapsed,
            }
        )
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    output = {
        "kind": "development_cached_predictions_with_actual_voice_verification",
        "weight_sha256": WEIGHT_SHA,
        "primary_run": 52811788766,
        "secondary_run": 52795891555,
        "primary_file_sha256": primary_hashes,
        "secondary_file_sha256": secondary_hashes,
        "memory_limit_bytes": int((cgroup / "memory.max").read_text()),
        "peak_bytes": int((cgroup / "memory.peak").read_text()),
        "process_peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "cpu_max": (cgroup / "cpu.max").read_text().split(),
        "memory_events": events,
        "examples": examples,
    }
    print(json.dumps(output, indent=2))
    assert not int(events["oom"]) and not int(events["oom_kill"])


if __name__ == "__main__":
    main()
