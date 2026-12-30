"""Overlap-inclusive DER and speaker-weighted JER for the frozen 50-case audit."""

from collections import Counter
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment


@dataclass(frozen=True)
class Turn:
    start: int
    end: int
    speaker: str


def score(
    reference: list[Turn],
    predicted: list[Turn],
    stop: int,
    *,
    speaker_details: bool = False,
) -> dict:
    """Score the full recording at exact ms boundaries with no forgiveness collar."""
    events = [(stop, 0, "", 0)]
    for side, turns in enumerate((reference, predicted)):
        for turn in turns:
            start, end = max(0, turn.start), min(stop, turn.end)
            if end > start:
                events += [
                    (start, side, turn.speaker, 1),
                    (end, side, turn.speaker, -1),
                ]
    active = [Counter(), Counter()]
    durations = [Counter(), Counter()]
    matched = Counter()
    matched_overlap = Counter()
    solo_duration = Counter()
    solo_covered = Counter()
    miss, false, alignable = 0, 0, 0
    miss_overlap, false_overlap, max_overlap, reference_overlap, overlap_ms = (
        0,
        0,
        0,
        0,
        0,
    )
    before = 0
    for t, side, name, delta in sorted(events):
        span = t - before
        ref, hyp = active
        if span:
            missed = max(0, len(ref) - len(hyp)) * span
            extra = max(0, len(hyp) - len(ref)) * span
            both = min(len(ref), len(hyp)) * span
            miss += missed
            false += extra
            alignable += both
            is_overlap = len(ref) > 1
            if speaker_details and len(ref) == 1:
                label = next(iter(ref))
                solo_duration[label] += span
                if hyp:
                    solo_covered[label] += span
            if is_overlap:
                overlap_ms += span
                reference_overlap += len(ref) * span
                miss_overlap += missed
                false_overlap += extra
                max_overlap += both
            for i in ref:
                for j in hyp:
                    matched[i, j] += span
                    if is_overlap:
                        matched_overlap[i, j] += span
            for count, speakers in zip(durations, active, strict=True):
                for label in speakers:
                    count[label] += span
        if delta:
            active[side][name] += delta
            if not active[side][name]:
                del active[side][name]
        before = t

    ref, hyp = durations
    total = sum(ref.values())
    if not total:
        raise ValueError("At least one reference speaker is required")
    pairs = np.array([[matched[i, j] for j in hyp] for i in ref], dtype=np.int64)
    jac = np.array(
        [[matched[i, j] / (ref[i] + hyp[j] - matched[i, j]) for j in hyp] for i in ref]
    )
    ri, hi = linear_sum_assignment(pairs, maximize=True)
    jr, jh = linear_sum_assignment(jac, maximize=True)
    correct = int(pairs[ri, hi].sum())
    ref_ids, hyp_ids = list(ref), list(hyp)
    overlap_correct = sum(
        matched_overlap[ref_ids[r], hyp_ids[h]] for r, h in zip(ri, hi, strict=True)
    )
    confusion = alignable - correct
    short_ref = {i for i, label in enumerate(ref_ids) if 500 <= ref[label] <= 5000}
    short_found = sum(
        i in short_ref and pairs[i, j] * 2 >= ref[ref_ids[i]]
        for i, j in zip(ri, hi, strict=True)
    )
    result = {
        "ref": len(ref),
        "hyp": len(hyp),
        "speaker_ms": total,
        "miss_ms": miss,
        "fa_ms": false,
        "conf_ms": confusion,
        "der": (miss + false + confusion) / total,
        "jer": 1 - float(jac[jr, jh].sum()) / len(ref),
        "short_reference": len(short_ref),
        "short_found": int(short_found),
        "overlap_ms": overlap_ms,
        "overlap_speaker_ms": reference_overlap,
        "overlap_error_ms": miss_overlap
        + false_overlap
        + max_overlap
        - overlap_correct,
    }
    if speaker_details:
        assigned = {ref_ids[r]: hyp_ids[h] for r, h in zip(ri, hi, strict=True)}
        result["speakers_by_duration"] = [
            {
                "duration_ms": ref[label],
                "solo_ms": solo_duration[label],
                "solo_covered_ms": solo_covered[label],
                "solo_correct_ms": matched[label, assigned.get(label)]
                - matched_overlap[label, assigned.get(label)],
                "correct_ms": matched[label, assigned.get(label)],
                "best_track_ms": max(
                    (matched[label, track] for track in hyp), default=0
                ),
            }
            for label in sorted(ref, key=lambda label: (ref[label], label))
        ]
    return result


def check_scorer():
    ref = [Turn(0, 1000, "a"), Turn(500, 1000, "b"), Turn(1000, 1600, "a")]
    assert score(ref, ref, 2000)["der"] == 0
    assert score(ref, [], 2000)["jer"] == 1
    assert score(ref, [], 2000)["der"] == 1
    relabel = [Turn(t.start, t.end, t.speaker.upper()) for t in ref]
    assert score(ref, relabel, 2000)["der"] == 0
    merged = score(ref, [Turn(0, 1700, "x")], 2000)
    assert merged["miss_ms"] == 500 and merged["fa_ms"] == 100
    assert merged["overlap_error_ms"] == 500
    assert abs(merged["jer"] - (1 - 0.5 * 1600 / 1700)) < 1e-10
    solo = ref + [Turn(1800, 2000, "b")]
    merged_with_details = score(
        solo, [Turn(0, 1700, "x"), Turn(1900, 2000, "x")], 2000, speaker_details=True
    )
    assert merged_with_details["speakers_by_duration"][0] == {
        "duration_ms": 700,
        "solo_ms": 200,
        "solo_covered_ms": 100,
        "solo_correct_ms": 0,
        "correct_ms": 0,
        "best_track_ms": 600,
    }
