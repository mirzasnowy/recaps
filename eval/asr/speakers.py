"""Score one mono 16 kHz PCM16 meeting against its RTTM. See speakers.md."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from app.services.asr.diarization import Turn, detect
from app.services.asr.engines import _read_samples


def score(reference, prediction, stop):
    # Sweep exact millisecond boundaries, including overlap, zero forgiveness collar.
    events = []
    for side, turns in enumerate((reference, prediction)):
        for t in turns:
            start, end = max(t.start, 0), min(t.end, stop)
            if start < end:
                events.extend([(start, side, t.speaker, 1), (end, side, t.speaker, -1)])
    active = [Counter(), Counter()]
    pairs = Counter()
    prev = total = missed = extra = matched = overlap = 0
    for now, side, label, delta in sorted(events):
        duration = now - prev
        r, h = active
        total += duration * len(r)
        overlap += duration * (len(r) > 1)
        missed += duration * max(0, len(r) - len(h))
        extra += duration * max(0, len(h) - len(r))
        matched += duration * min(len(r), len(h))
        for i in r:
            for j in h:
                pairs[i, j] += duration
        active[side][label] += delta
        if not active[side][label]:
            del active[side][label]
        prev = now
    # Optimal one-to-one assignment with unmatched speakers allowed.
    truth = sorted({t.speaker for t in reference if t.start < stop})
    found = sorted({t.speaker for t in prediction if t.start < stop})
    if not total or len(truth) > 10:
        raise ValueError("Expected 1–10 reference speakers")
    best = {0: 0}
    for j in found:
        for mask, value in list(best.items()):
            for idx, i in enumerate(truth):
                bit = 1 << idx
                if not mask & bit:
                    best[mask | bit] = max(best.get(mask | bit, 0), value + pairs[i, j])
    confused = matched - max(best.values())
    return dict(
        reference=len(truth),
        detected=len(found),
        overlap_s=overlap / 1000,
        speaker_s=total / 1000,
        miss_s=missed / 1000,
        false_alarm_s=extra / 1000,
        confusion_s=confused / 1000,
        der=round((missed + extra + confused) / total, 4),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("wav", type=Path)
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--threshold", type=float, default=0.76)
    args = parser.parse_args()
    samples = _read_samples(str(args.wav))
    if args.seconds:
        samples = samples[: args.seconds * 16000]
    reference = []
    labels = {}
    for line in args.wav.with_suffix(".rttm").read_text().splitlines():
        if line.startswith("SPEAKER "):
            fields = line.split()
            start = round(float(fields[3]) * 1000)
            speaker = labels.setdefault(fields[7], len(labels))
            reference.append(
                Turn(start, start + round(float(fields[4]) * 1000), speaker)
            )
    before = time.perf_counter()
    turns = detect(samples, args.models, args.threshold)
    print(
        json.dumps(
            dict(
                recording=args.wav.stem,
                seconds=len(samples) / 16000,
                elapsed=round(time.perf_counter() - before, 2),
                **score(reference, turns, len(samples) // 16),
            )
        )
    )
