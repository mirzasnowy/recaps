"""Compute time-constrained transcript metrics from anonymous STM files."""

import argparse
import json
from decimal import Decimal
from pathlib import Path


def counts(by_recording):
    return {
        key: sum(int(getattr(result, key)) for result in by_recording.values())
        for key in ("errors", "length", "insertions", "deletions", "substitutions")
    }


def rate(value):
    if value["length"] <= 0:
        raise ValueError("Reference has no scorable words")
    return value["errors"] / value["length"]


def score_words(reference, baseline, hypothesis, speaker_oracle, collar=0.5):
    from meeteval import io, wer

    duration_tolerance = Decimal(str(collar))
    ref, base, hyp, oracle = (
        io.load(str(f))
        for f in (
            reference,
            baseline,
            hypothesis,
            speaker_oracle,
        )
    )
    # ORC tolerates interleaved language and simultaneous utterances without
    # charging the same speaker assignment error twice. The time constraint
    # disallows matching the right word far away on the recording timeline.
    no_speaker = {}
    speaker_result = {}
    for name, transcription in (("baseline", base), ("candidate", hyp)):
        collapsed = transcription.to_seglst().map(
            lambda row: {**row, "speaker": "stream"}
        )
        result = counts(wer.tcorcwer(ref, collapsed, collar=duration_tolerance))
        no_speaker[name] = {**result, "rate": rate(result)}

    for name, transcription in (("candidate", hyp), ("oracle", oracle)):
        result = counts(wer.tcpwer(ref, transcription, collar=duration_tolerance))
        speaker_result[name] = {**result, "rate": rate(result)}

    if no_speaker["candidate"]["length"] != speaker_result["candidate"]["length"]:
        raise ValueError(
            "Text and speaker metrics do not score the same reference words"
        )
    return {
        "collar_s": collar,
        "text": no_speaker,
        "speaker": speaker_result,
        "text_regression_pp": 100
        * (no_speaker["candidate"]["rate"] - no_speaker["baseline"]["rate"]),
        "speaker_gap_pp": 100
        * (speaker_result["candidate"]["rate"] - speaker_result["oracle"]["rate"]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("oracle", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            score_words(args.reference, args.baseline, args.candidate, args.oracle)
        )
    )
