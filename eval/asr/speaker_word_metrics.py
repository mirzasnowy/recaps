"""Compute time-constrained transcript metrics from anonymous STM files."""

import argparse
import json
from bisect import bisect_left, bisect_right
from collections import defaultdict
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


def match_word_timings(gold, observed, tolerance_ms=500):
    """Maximize exact one-to-one word matches, then minimize timing error."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import min_weight_full_bipartite_matching

    observed_by_word = defaultdict(list)
    for index, (word, middle, _) in enumerate(observed):
        observed_by_word[word].append((middle, index))
    for candidates in observed_by_word.values():
        candidates.sort()
    # Each reference has its own unmatched column. The cost ensures one more
    # match always outweighs the largest possible total difference in timing.
    unmatched = (len(gold) + 1) * (tolerance_ms + 1)
    offsets = [0]
    columns = []
    costs = []
    for index, (word, middle, _) in enumerate(gold):
        candidates = observed_by_word[word]
        left = bisect_left(candidates, (middle - tolerance_ms, -1))
        right = bisect_right(candidates, (middle + tolerance_ms, len(observed)))
        for position, hypothesis in candidates[left:right]:
            columns.append(hypothesis)
            costs.append(abs(position - middle) + 1)
        columns.append(len(observed) + index)
        costs.append(unmatched)
        offsets.append(len(costs))
    if not gold:
        return []
    problem = csr_matrix(
        (costs, columns, offsets), shape=(len(gold), len(observed) + len(gold))
    )
    rows, matched = min_weight_full_bipartite_matching(problem)
    return [
        (int(i), int(j))
        for i, j in zip(rows, matched, strict=True)
        if j < len(observed)
    ]


def matched_word_labels(reference, observations, speaker_turns, *, overlap=False):
    """Check exact word matches in a single reference activity group."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    def timed_words(rows, isolated=False):
        for row in rows:
            if len(row["words"].split()) != 1:
                continue
            middle = round(500 * (row["start_time"] + row["end_time"]))
            if isolated:
                active_count = len(
                    {
                        turn.speaker
                        for turn in speaker_turns
                        if turn.start <= middle < turn.end
                    }
                )
                if not active_count or (active_count >= 2) != overlap:
                    continue
            yield row["words"], middle, row["speaker"]

    gold = list(timed_words(reference, isolated=True))
    observed = list(timed_words(row for aligned, row in observations if aligned))
    pairs = [
        (gold[i][2], observed[j][2]) for i, j in match_word_timings(gold, observed)
    ]
    gold_speakers = {name: i for i, name in enumerate(sorted({v[2] for v in gold}))}
    observed_speakers = {
        name: i
        for i, name in enumerate(sorted({v[2] for v in observed} - {"unassigned"}))
    }
    votes = np.zeros((len(gold_speakers), len(observed_speakers)), dtype=np.int32)
    labeled = 0
    for actual, predicted in pairs:
        if predicted != "unassigned":
            votes[gold_speakers[actual], observed_speakers[predicted]] += 1
            labeled += 1
    true_ids, predicted_ids = linear_sum_assignment(votes, maximize=True)
    return {
        "eligible_overlap_words" if overlap else "eligible_nonoverlap_words": len(gold),
        "matched_exact_words": len(pairs),
        "matched_with_label": labeled,
        "matched_with_correct_label": int(votes[true_ids, predicted_ids].sum()),
    }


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
