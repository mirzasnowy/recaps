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
RELEASE = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models"
)


def development_cases(directory):
    """Freeze the development subset without looking at model scores."""
    specification = download(
        directory, "dataset_specification.csv", f"{SOURCE}/dataset_specification.csv"
    )
    by_speaker_count = defaultdict(list)
    with specification.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            if row["Category Code"] != "POD":
                continue
            count = int(row["Unique Speakers"])
            if 2 <= count <= 6 and 10 <= float(row["Duration (Seconds)"]) <= 90:
                by_speaker_count[count].append(row["Filename"])

    selected = []
    for files in by_speaker_count.values():
        files.sort()
    while len(selected) < 12 and any(by_speaker_count.values()):
        for count in sorted(by_speaker_count):
            if by_speaker_count[count] and len(selected) < 12:
                selected.append((by_speaker_count[count].pop(0), count))
    if len(selected) != 12:
        raise ValueError("Expected 12 development recordings")
    return selected


def control_models(root):
    models = model_directory(root)
    candidate = root / "camp"
    candidate.mkdir()
    shutil.copyfile(models / "segmentation.onnx", candidate / "segmentation.onnx")
    embedding = download(candidate, "embedding.onnx", f"{RELEASE}/{CAMP_MODEL}")
    if hashlib.sha256(embedding.read_bytes()).hexdigest() != CAMP_SHA:
        raise ValueError("Unexpected CAM++ model")
    return {"wespeaker": models, "campp": candidate}


def main():
    from app.services.asr import diarization

    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    check_scorer()

    with (
        TemporaryDirectory(prefix="recaps-maleo-") as tmp,
        args.results.open("w", encoding="utf8") as output,
    ):
        root = Path(tmp)
        selected = development_cases(root)
        models = control_models(root)
        print("Development cases:", ", ".join(name for name, _ in selected), flush=True)
        for name, expected in selected:
            wav = download(root, name + ".wav", f"{SOURCE}/AUDIO/{name}.wav")
            rttm = download(root, name + ".rttm", f"{SOURCE}/RTTM_REF/{name}.rttm")
            signal = read_audio(wav, 90)[:, 0]
            samples = signal.astype(np.float32) / 32768
            reference = read_rttm(rttm)
            stop = len(samples) // 16
            receipt = {
                "id": name,
                "human_reference": "Maleo RTTM_REF",
                "dataset_revision": REVISION,
                "signal_sha256": hashlib.sha256(signal.tobytes()).hexdigest(),
                "reference_sha256": hashlib.sha256(rttm.read_bytes()).hexdigest(),
                "duration_ms": stop,
                "models": {},
            }
            for variant, path in models.items():
                for threshold in (0.56, 0.66, 0.76, 0.86):
                    before = time.monotonic()
                    result = diarization.detect(
                        samples, path, threshold, refine_labels=False
                    )
                    summary = score(reference, result, stop)
                    if summary["ref"] != expected:
                        raise ValueError(f"{name}: speaker count and RTTM disagree")
                    receipt["models"][f"{variant}/{threshold:.2f}"] = {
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
