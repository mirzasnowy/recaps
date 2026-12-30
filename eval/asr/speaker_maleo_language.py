"""Find candidates for human language review in Maleo's annotated conversations."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from speaker_bench import download, read_audio, read_rttm
from speaker_holdout import sha256
from speaker_maleo import SOURCE, development_cases

FRAME_MS = 3000
PROBABILITY_FLOOR = 0.65


def voiced_windows(turns, stop, minimum_ms=2000):
    from app.services.asr.diarization import _exclusive_turns

    windows = []
    for speaker, spans in _exclusive_turns(turns).items():
        for span in spans:
            for start in range(max(0, span.start), min(stop, span.end), FRAME_MS):
                end = min(start + FRAME_MS, span.end, stop)
                if end - start >= minimum_ms:
                    windows.append((start, end, speaker))
    return sorted(windows)


def scan_clip(model, samples, turns):
    observations = []
    for start, end, speaker in voiced_windows(turns, len(samples) // 16):
        label, probability, scores = model.detect_language(
            audio=samples[start * 16 : end * 16]
        )
        candidates = dict(scores)
        observations.append(
            {
                "start_ms": start,
                "end_ms": end,
                "speaker": speaker,
                "model_top_language": label,
                "confidence": round(float(probability), 4),
                "p_id": round(float(candidates.get("id", 0)), 4),
                "p_en": round(float(candidates.get("en", 0)), 4),
            }
        )
    strong = [row for row in observations if row["confidence"] >= PROBABILITY_FLOOR]
    eligible_languages = {row["model_top_language"] for row in strong}
    english = [row for row in strong if row["model_top_language"] == "en"]
    indonesian = [row for row in strong if row["model_top_language"] == "id"]
    return {
        "review_priority": (
            "high"
            if {"en", "id"} <= eligible_languages
            else "uncertain"
            if any(row["p_en"] >= 0.25 for row in observations)
            else "low"
        ),
        "id_and_en_in_same_speaker": bool(
            {r["speaker"] for r in english} & {r["speaker"] for r in indonesian}
        ),
        "high_confidence_id_ms": sum(r["end_ms"] - r["start_ms"] for r in indonesian),
        "high_confidence_en_ms": sum(r["end_ms"] - r["start_ms"] for r in english),
        "observations": observations,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--shard", type=int, required=True)
    parser.add_argument("--category", choices=("POD", "TSH"), default="POD")
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    count, shards = (45, 3) if args.category == "POD" else (20, 2)
    if not 0 <= args.shard < shards:
        parser.error("Shard index is outside the selected category")

    from faster_whisper import WhisperModel

    if os.environ.get("OMP_NUM_THREADS") != "1":
        raise SystemExit("Run language candidate screening on one inference thread")
    model = WhisperModel(
        str(args.model), device="cpu", compute_type="int8", cpu_threads=1
    )
    with (
        TemporaryDirectory(prefix="recaps-maleo-language-") as tmp,
        args.output.open("w", encoding="utf8") as output,
    ):
        root = Path(tmp)
        clips = sorted(development_cases(root, count, category=args.category))
        for case, speaker_count in clips[args.shard :: shards]:
            wav = download(root, f"{case}.wav", f"{SOURCE}/AUDIO/{case}.wav")
            rttm = download(root, f"{case}.rttm", f"{SOURCE}/RTTM_REF/{case}.rttm")
            signal = read_audio(wav, 90)[:, 0]
            turns = read_rttm(rttm)
            if len({turn.speaker for turn in turns}) != speaker_count:
                raise ValueError(
                    f"{case}: reference speaker count differs from the dataset card"
                )
            row = {
                "id": case,
                "source_audio_sha256": sha256(wav),
                "signal_sha256": hashlib.sha256(signal.tobytes()).hexdigest(),
                "reference_sha256": sha256(rttm),
                "rttm_speakers": speaker_count,
                "category": args.category,
                "language_review": "pending",
                **scan_clip(model, signal.astype(np.float32) / 32768, turns),
            }
            print(json.dumps(row), file=output, flush=True)
            print(case, row["review_priority"], len(row["observations"]), flush=True)


if __name__ == "__main__":
    main()
