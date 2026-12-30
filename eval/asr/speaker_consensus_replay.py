"""Prediction-only speaker recovery, replayed against pinned manual annotations.

No reference labels, reference count, case ID or language enter recover(). This
is a development experiment, not a release result or a new neural inference.
"""

import argparse
import hashlib
import json
import time
from collections import Counter
from itertools import groupby
from pathlib import Path


def spans(primary, secondary):
    events = []
    for side, turns in enumerate((primary, secondary)):
        for start, end, speaker in turns:
            if end > start:
                events.extend(((start, side, speaker, 1), (end, side, speaker, -1)))
    active = [Counter(), Counter()]
    before = 0
    for stamp, group in groupby(sorted(events), key=lambda item: item[0]):
        if stamp > before:
            yield before, stamp, set(active[0]), set(active[1])
        for _, side, speaker, delta in group:
            active[side][speaker] += delta
            if not active[side][speaker]:
                del active[side][speaker]
        before = stamp


def recover(
    primary,
    secondary,
    *,
    min_solo=500,
    max_duration=5000,
    purity=0.8,
    allowed_tracks=None,
):
    """Split a dominant track only for an independently supported residual voice.

    Keep the primary speech boundaries. When the secondary model says both
    its core voice and the residual voice speak, retain the primary label too.
    Otherwise replace that primary label, never create speech outside it.
    """
    timeline = list(spans(primary, secondary))
    joint, duration, solo = Counter(), Counter(), Counter()
    primary_labels = {speaker for _, _, speaker in primary}
    secondary_labels = {speaker for _, _, speaker in secondary}
    for start, end, first, other in timeline:
        length = end - start
        for label in other:
            duration[label] += length
            if len(other) == 1:
                solo[label] += length
            for main in first:
                joint[main, label] += length
    core = (
        {
            main: max(secondary_labels, key=lambda label: (joint[main, label], label))
            for main in primary_labels
        }
        if secondary_labels
        else {}
    )
    candidates = []
    for label in secondary_labels - set(core.values()):
        if allowed_tracks is not None and label not in allowed_tracks:
            continue
        if (
            solo[label] < min_solo
            or (max_duration is not None and duration[label] > max_duration)
            or not primary_labels
        ):
            continue
        main = max(primary_labels, key=lambda item: (joint[item, label], item))
        if joint[main, label] >= purity * duration[label]:
            candidates.append((label, main))
    # The experiment's supported backend has eight global speaker slots.
    candidates.sort(key=lambda item: (-solo[item[0]], -duration[item[0]], item[0]))
    candidates = candidates[: max(0, 8 - len(primary_labels))]
    if not candidates:
        return primary, []
    names = {label: f"recovered:{label}" for label, _ in candidates}
    if primary_labels & set(names.values()):
        raise ValueError("Recovery labels collide with input labels")
    output = []
    for start, end, first, other in timeline:
        labels = set(first)
        for label, main in candidates:
            if label in other and main in first:
                if core[main] not in other:
                    labels.discard(main)
                labels.add(names[label])
        output.extend((start, end, label) for label in labels)
    merged = []
    for start, end, label in sorted(output, key=lambda item: (item[2], item[0])):
        if merged and merged[-1][2] == label and merged[-1][1] == start:
            merged[-1] = (merged[-1][0], end, label)
        else:
            merged.append((start, end, label))
    return sorted(merged), [label for label, _ in candidates]


def check_recovery():
    main = [(0, 6000, "x")]
    distinct = [(0, 2000, "a"), (2000, 3000, "b"), (3000, 6000, "a")]
    actual, labels = recover(main, distinct)
    assert actual == [(0, 2000, "x"), (2000, 3000, "recovered:b"), (3000, 6000, "x")]
    assert labels == ["b"]
    assert recover(main, distinct, allowed_tracks=set())[0] is main
    assert recover(main, distinct, allowed_tracks={"b"})[0] == actual
    assert recover(main, [(0, 6000, "a"), (2000, 2200, "b")])[0] is main
    assert recover(main, [])[0] is main
    # One solo interval supports an additional overlapping interval.
    overlap = distinct + [(4000, 4500, "b")]
    result, _ = recover(main, overlap)
    assert (4000, 4500, "recovered:b") in result
    assert (3000, 6000, "x") in result
    # A proposed label equally spans two established voices; do not split either.
    ambiguous = [(0, 2000, "a"), (2000, 4000, "c"), (4000, 6000, "b")]
    two = [(0, 3000, "x"), (3000, 6000, "y")]
    assert recover(two, ambiguous)[0] is two


def records(directory, name):
    rows = {}
    provenance = {}
    for path in sorted(directory.rglob(name)):
        raw = path.read_bytes()
        provenance[str(path.relative_to(directory))] = hashlib.sha256(raw).hexdigest()
        for row in json.loads(raw)["examples"]:
            if row["id"] in rows:
                raise ValueError("Duplicate case in cached predictions")
            rows[row["id"]] = row
    if len(rows) != 65 or len({row["signal_sha256"] for row in rows.values()}) != 65:
        raise ValueError("Expected 65 distinct development recordings")
    return rows, provenance


def prepare(primary, destination):
    from speaker_bench import download
    from speaker_maleo import SOURCE

    destination.mkdir(parents=True, exist_ok=True)
    for case in primary:
        path = download(destination, case + ".rttm", f"{SOURCE}/RTTM_REF/{case}.rttm")
        if (
            hashlib.sha256(path.read_bytes()).hexdigest()
            != primary[case]["reference_sha256"]
        ):
            raise ValueError("Manual reference checksum differs from inference run")


def main():
    from speaker_bench import read_rttm
    from speaker_scores import Turn, check_scorer, score

    parser = argparse.ArgumentParser()
    parser.add_argument("primary", type=Path)
    parser.add_argument("secondary", type=Path)
    parser.add_argument("references", type=Path)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    check_recovery()
    check_scorer()
    primary, hashes = records(args.primary, "nemotron-probe.json")
    secondary, control_hashes = records(args.secondary, "sortformer-probe.json")
    if set(primary) != set(secondary):
        raise ValueError("Unmatched development cohorts")
    if args.prepare:
        prepare(primary, args.references)
        return
    rows = []
    variants = {
        "short_500": {"min_solo": 500},
        "short_1000": {"min_solo": 1000},
        "supported_1000": {"min_solo": 1000, "max_duration": None},
        "strict_2000": {"min_solo": 2000, "max_duration": None, "purity": 0.9},
    }
    for case, row in sorted(primary.items()):
        control = secondary[case]
        for field in ("signal_sha256", "duration_ms"):
            if row[field] != control[field]:
                raise ValueError("Cached models used different PCM")
        path = args.references / (case + ".rttm")
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["reference_sha256"]:
            raise ValueError("Reference checksum changed after preparation")
        first = [
            (round(t["start"] * 1000), round(t["end"] * 1000), str(t["speaker"]))
            for t in row["prediction_turns"]["nemotron"]
        ]
        other = [
            (a, b, str(s)) for a, b, s in control["prediction_turns"]["linked_global"]
        ]
        # recover() never sees the reference or case ID.
        outputs = {"primary": first, "secondary": other}
        changes, elapsed = {}, {}
        for variant, settings in variants.items():
            before = time.monotonic()
            outputs[variant], changes[variant] = recover(first, other, **settings)
            elapsed[variant] = time.monotonic() - before
        reference = read_rttm(path)
        scores = {
            key: score(
                reference,
                [Turn(*t) for t in turns],
                row["duration_ms"],
                speaker_details=True,
            )
            for key, turns in outputs.items()
        }
        for name, original in (
            ("primary", row["nemotron"]),
            ("secondary", control["linked_global"]),
        ):
            for field in (
                "speaker_ms",
                "miss_ms",
                "fa_ms",
                "conf_ms",
                "hyp",
                "short_found",
            ):
                if scores[name][field] != original[field]:
                    raise ValueError(
                        f"Replay is not score-identical: {case}/{name}/{field}"
                    )
        rows.append(
            {
                "id": case,
                "signal_sha256": row["signal_sha256"],
                "reference_sha256": row["reference_sha256"],
                "duration_ms": row["duration_ms"],
                "scores": scores,
                "proposed_tracks": changes,
                "recovery_seconds": elapsed,
            }
        )
    print(
        json.dumps(
            {
                "kind": "development_cached_prediction_replay",
                "reference_used_by_recovery": False,
                "primary_run": 52811788766,
                "secondary_run": 52795891555,
                "primary_file_sha256": hashes,
                "secondary_file_sha256": control_hashes,
                "configurations": variants,
                "examples": rows,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
