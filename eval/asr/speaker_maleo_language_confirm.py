"""Cross-check candidate Maleo language spans with an independent classifier."""

import argparse
import hashlib
import json
import wave
from pathlib import Path

MODEL_REVISION = "0253049ae131d6a4be1c4f0d8b0ff483a0f8c8e9"


def shortlist(directory):
    source = [
        json.loads(line)
        for file in sorted(directory.rglob("maleo-candidates.jsonl"))
        for line in file.read_text(encoding="utf8").splitlines()
    ]
    if len(source) != 45 or len({row["id"] for row in source}) != 45:
        raise ValueError("Screening did not cover exactly 45 unique podcast clips")
    return [row for row in source if row["review_priority"] != "low"]


def selected_spans(candidate):
    rows = candidate["observations"]
    english = sorted(
        (row for row in rows if row["p_en"] >= 0.25),
        key=lambda row: row["p_en"],
        reverse=True,
    )
    indonesian = sorted(
        (row for row in rows if row["p_id"] >= 0.65 and row["p_en"] < 0.25),
        key=lambda row: row["p_id"],
        reverse=True,
    )
    return sorted(english + indonesian[:3], key=lambda row: row["start_ms"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("screen", type=Path)
    parser.add_argument("audio", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    candidates = shortlist(args.screen)

    import numpy as np
    import torch
    from speechbrain.inference.classifiers import EncoderClassifier

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    engine = EncoderClassifier.from_hparams(
        source=str(args.model),
        savedir="/tmp/language-check",
        overrides={"pretrained_path": str(args.model)},
        run_opts={"device": "cpu"},
    )
    directory = args.audio
    with args.output.open("w", encoding="utf8") as output:
        for row in candidates:
            case = row["id"]
            with wave.open(str(directory / f"{case}.wav"), "rb") as source:
                if source.getparams()[:3] != (1, 2, 16000):
                    raise ValueError("Cross-check requires mono PCM16 at 16 kHz")
                pcm = source.readframes(source.getnframes())
            source_hash = hashlib.sha256(pcm).hexdigest()
            if source_hash != row["signal_sha256"]:
                raise ValueError(f"{case}: audio differs from the screening run")
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
            spans = []
            for span in selected_spans(row):
                start, end = span["start_ms"], span["end_ms"]
                audio = torch.from_numpy(samples[start * 16 : end * 16])
                with torch.inference_mode():
                    _, score, _, label = engine.classify_batch(audio.unsqueeze(0))
                spans.append(
                    {
                        **span,
                        "second_language": label[0].split(":", 1)[0],
                        "second_returned_score": round(float(score.item()), 4),
                    }
                )
            receipt = {
                "id": case,
                "signal_sha256": source_hash,
                "reference_sha256": row["reference_sha256"],
                "rttm_speakers": row["rttm_speakers"],
                "model_revision": MODEL_REVISION,
                "evidence": "two_model_screen_human_review_pending",
                "spans": spans,
            }
            print(json.dumps(receipt), file=output, flush=True)


if __name__ == "__main__":
    main()
