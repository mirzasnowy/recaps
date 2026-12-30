"""Compare speaker embeddings on manually annotated Indonesian speech."""

import argparse
import csv
import hashlib
import json
import os
import shutil
import time
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from speaker_bench import download, model_directory, read_audio, read_rttm
from speaker_scores import check_scorer, score

REVISION = "dba98a24af51b991a7bf703242a41ff266bd15b8"
SOURCE = f"https://huggingface.co/datasets/maleo-ai/maleo-short-1.5H/resolve/{REVISION}"
CAMP_MODEL = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
CAMP_SHA = "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"
ERES_MODEL = "3dspeaker_speech_eres2net_base_200k_sv_zh-cn_16k-common.onnx"
ERES_SHA = "78d4730ad5a6dc1ed86914e2d76c796c6bfc6852f558dd1cbb9b16abd3c3f672"
RELEASE = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models"
)


def development_cases(directory, size=12, *, category="POD"):
    """Freeze the development subset without looking at model scores."""
    specification = download(
        directory, "dataset_specification.csv", f"{SOURCE}/dataset_specification.csv"
    )
    by_speaker_count = defaultdict(list)
    with specification.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            if row["Category Code"] != category:
                continue
            count = int(row["Unique Speakers"])
            if 2 <= count <= 6 and 10 <= float(row["Duration (Seconds)"]) <= 90:
                by_speaker_count[count].append(row["Filename"])

    selected = []
    for files in by_speaker_count.values():
        files.sort()
    while len(selected) < size and any(by_speaker_count.values()):
        for count in sorted(by_speaker_count):
            if by_speaker_count[count] and len(selected) < size:
                selected.append((by_speaker_count[count].pop(0), count))
    if len(selected) != size:
        raise ValueError(f"Expected {size} development recordings")
    return selected


def control_models(root, expanded=False):
    models = model_directory(root)
    alternatives = [("campp", CAMP_MODEL, CAMP_SHA)]
    if expanded:
        alternatives.append(("eres2net", ERES_MODEL, ERES_SHA))
    paths = {"wespeaker": models}
    for name, filename, digest in alternatives:
        candidate = root / name
        candidate.mkdir()
        shutil.copyfile(models / "segmentation.onnx", candidate / "segmentation.onnx")
        embedding = download(candidate, "embedding.onnx", f"{RELEASE}/{filename}")
        with embedding.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected {name} model")
        paths[name] = candidate
    return paths


def even_levels(samples):
    """Bound the gain on quieter speech without amplifying near-silence."""
    frames = samples[: len(samples) // 320 * 320].reshape(-1, 320)
    energy = np.sqrt(np.mean(frames**2, axis=1))
    rms = np.sqrt(np.convolve(energy**2, np.ones(15) / 15, mode="same"))
    identified = rms > max(0.006, np.percentile(rms, 10) * 3)
    if not np.any(identified):
        return samples
    target = min(0.1, np.percentile(rms[identified], 70))
    gain = np.ones_like(rms)
    gain[identified] = np.clip(target / rms[identified], 1.0, 2.8)
    timeline = np.arange(len(samples))
    smooth_gain = np.interp(timeline, np.arange(len(gain)) * 320 + 160, gain)
    return np.clip(samples * smooth_gain, -1, 1).astype(np.float32)


def configurations(models, study, expected):
    if study == "threshold-validation":
        return [
            (f"wespeaker/{threshold:.2f}", models["wespeaker"], threshold, {}, False)
            for threshold in (0.66, 0.76)
        ]
    if study in ("embeddings", "embeddings-expanded"):
        thresholds = (
            (0.66, 0.76) if study == "embeddings-expanded" else (0.56, 0.66, 0.76, 0.86)
        )
        return [
            (f"{variant}/{threshold:.2f}", path, threshold, {}, False)
            for variant, path in models.items()
            for threshold in thresholds
        ]
    current = models["wespeaker"]
    return [
        ("default", current, 0.76, {}, False),
        ("best_previous_threshold", current, 0.66, {}, False),
        ("short_onset", current, 0.66, {"min_duration_on": 0.12}, False),
        (
            "short_gaps",
            current,
            0.66,
            {"min_duration_on": 0.12, "min_duration_off": 0.14},
            False,
        ),
        ("balanced_levels", current, 0.66, {}, True),
        # Knows the reference count. Report only as a diagnostic of what remains
        # after perfect counting, never as a deployable quality score.
        ("oracle_count_only", current, 0.66, {"cluster_count": expected}, False),
    ]


def main():
    from app.services.asr import diarization

    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument(
        "--study",
        choices=(
            "embeddings",
            "embeddings-expanded",
            "segmentation",
            "reassignment",
            "threshold-validation",
        ),
        default="embeddings",
    )
    args = parser.parse_args()
    check_scorer()

    with (
        TemporaryDirectory(prefix="recaps-maleo-") as tmp,
        args.results.open("w", encoding="utf8") as output,
    ):
        root = Path(tmp)
        expanded = args.study in ("reassignment", "embeddings-expanded")
        validation = args.study == "threshold-validation"
        selected = (
            development_cases(root, 45)[28:]
            if validation
            else development_cases(root, 28 if expanded else 12)
        )
        models = (
            control_models(root, expanded)
            if args.study in ("embeddings", "embeddings-expanded")
            else {"wespeaker": model_directory(root)}
        )
        print("Development cases:", ", ".join(name for name, _ in selected), flush=True)
        for position, (name, expected) in enumerate(selected):
            subset = "initial" if position < 12 else "additional"
            if validation:
                subset = "unused_clips"
            wav = download(root, name + ".wav", f"{SOURCE}/AUDIO/{name}.wav")
            rttm = download(root, name + ".rttm", f"{SOURCE}/RTTM_REF/{name}.rttm")
            signal = read_audio(wav, 90)[:, 0]
            samples = signal.astype(np.float32) / 32768
            reference = read_rttm(rttm)
            stop = len(samples) // 16
            receipt = {
                "id": name,
                "study": args.study,
                "development_subset": subset,
                "human_reference": "Maleo RTTM_REF",
                "dataset_revision": REVISION,
                "signal_sha256": hashlib.sha256(signal.tobytes()).hexdigest(),
                "reference_sha256": hashlib.sha256(rttm.read_bytes()).hexdigest(),
                "duration_ms": stop,
                "models": {},
            }
            if args.study == "reassignment":
                from speaker_reassignment import clean_embeddings, reassign

                path = models["wespeaker"]
                started = time.monotonic()
                baseline = diarization.detect(samples, path)
                base_time = time.monotonic() - started
                receipt["models"]["default"] = {
                    **score(reference, baseline, stop),
                    "time_s": base_time,
                }
                started = time.monotonic()
                vectors = clean_embeddings(samples, baseline, path)
                embedding_time = time.monotonic() - started
                for margin in (0.10, 0.18):
                    started = time.monotonic()
                    turns = reassign(baseline, vectors, margin)
                    elapsed = base_time + embedding_time + time.monotonic() - started
                    receipt["models"][f"reassigned/{margin:.2f}"] = {
                        **score(reference, turns, stop),
                        "time_s": elapsed,
                        "changed_turns": sum(
                            a.speaker != b.speaker
                            for a, b in zip(baseline, turns, strict=True)
                        ),
                    }
                if receipt["models"]["default"]["ref"] != expected:
                    raise ValueError(f"{name}: speaker count and RTTM disagree")
            probes = (
                []
                if args.study == "reassignment"
                else configurations(models, args.study, expected)
            )
            for variant, path, threshold, options, balance in probes:
                before = time.monotonic()
                audio = even_levels(samples) if balance else samples
                result = diarization.detect(
                    audio, path, threshold, refine_labels=False, **options
                )
                summary = score(reference, result, stop)
                if summary["ref"] != expected:
                    raise ValueError(f"{name}: speaker count and RTTM disagree")
                receipt["models"][variant] = {
                    **summary,
                    "time_s": time.monotonic() - before,
                }
            output.write(json.dumps(receipt) + "\n")
            output.flush()
            print(
                name,
                "DER",
                ", ".join(f"{k}={v['der']:.2%}" for k, v in receipt["models"].items()),
                flush=True,
            )


if __name__ == "__main__":
    if os.environ.get("OMP_NUM_THREADS") != "1":
        raise SystemExit("Use one thread for inference")
    main()
