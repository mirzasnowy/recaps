"""Score one mono 16 kHz PCM16 meeting against its RTTM. See speakers.md."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from app.services.asr.diarization import Turn, detect, refine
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
    return {
        "reference": len(truth),
        "detected": len(found),
        "overlap_s": overlap / 1000,
        "speaker_s": total / 1000,
        "miss_s": missed / 1000,
        "false_alarm_s": extra / 1000,
        "confusion_s": confused / 1000,
        "der": round((missed + extra + confused) / total, 4),
    }


def read_rttm(path):
    reference = []
    labels = {}
    for line in path.read_text(encoding="utf8").splitlines():
        if line.startswith("SPEAKER "):
            fields = line.split()
            start = round(float(fields[3]) * 1000)
            speaker = labels.setdefault(fields[7], len(labels))
            reference.append(
                Turn(start, start + round(float(fields[4]) * 1000), speaker)
            )
    return reference


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("wav", type=Path)
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--threshold", type=float, default=0.76)
    parser.add_argument("--asr", choices=["id", "en", "mixed"])
    args = parser.parse_args()
    if args.seconds is not None and args.seconds < 1:
        parser.error("Duration must be positive")
    samples = _read_samples(str(args.wav))
    if args.seconds:
        samples = samples[: args.seconds * 16000]
    ref = read_rttm(args.wav.with_suffix(".rttm"))
    before = time.perf_counter()
    if args.asr:
        if args.seconds:
            parser.error("Trim the ASR audio and reference together before scoring")
        from app.services.asr.engines import FasterWhisperEngine, transcribe_upload

        segments = transcribe_upload(
            str(args.wav), args.asr, FasterWhisperEngine(), speakers=str(args.models)
        )
        turns = [Turn(s.start_ms, s.end_ms, s.speaker) for s in segments if s.speaker]
        print(
            json.dumps(
                dict(
                    stage="asr",
                    labeled=len(turns),
                    segments=len(segments),
                    languages=sorted({str(s.language) for s in segments}),
                    elapsed=round(time.perf_counter() - before, 2),
                    **score(ref, turns, len(samples) // 16),
                )
            )
        )
        return

    raw = detect(samples, args.models, args.threshold, refine_labels=False)
    base_time = time.perf_counter() - before
    turns = refine(samples, args.models, raw)
    total_time = time.perf_counter() - before
    for stage, output, elapsed in (
        ("initial", raw, base_time),
        ("new", turns, total_time),
    ):
        print(
            json.dumps(
                dict(
                    recording=args.wav.stem,
                    stage=stage,
                    seconds=len(samples) / 16000,
                    elapsed=round(elapsed, 2),
                    **score(ref, output, len(samples) // 16),
                )
            )
        )


if __name__ == "__main__":
    main()
