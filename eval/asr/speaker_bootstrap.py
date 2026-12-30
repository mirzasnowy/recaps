"""Bootstrap paired diarization results without treating reused sessions as independent."""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path


def session_components(rows):
    """Unite examples that reuse any of the same source sessions."""
    owner = {}
    parent = list(range(len(rows)))

    def representative(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, row in enumerate(rows):
        sources = row.get("parents", ())
        if not sources or not row.get("signal_sha256"):
            raise ValueError(f"{row['id']}: missing source groups or PCM checksum")
        if row.get("group") == "synth":
            sources = [*sources, "shared-local-tts-voices"]
        for source in sources:
            original = owner.setdefault(source, i)
            parent[representative(i)] = representative(original)
    families = defaultdict(list)
    for i, row in enumerate(rows):
        families[representative(i)].append(row)
    return list(families.values())


def bucket(records, before, after):
    values = []
    for variant in (before, after):
        scores = [r[variant] for r in records]
        mass = sum(s["speaker_ms"] for s in scores)
        errors = sum(s["miss_ms"] + s["fa_ms"] + s["conf_ms"] for s in scores)
        if mass <= 0:
            raise ValueError(f"{variant}: no scored speech")
        values += [errors, mass, sum(s["hyp"] == s["ref"] for s in scores)]
    return (*values, len(records))


def delta(clusters):
    error_old, mass_old, count_old, error_new, mass_new, count_new, n = map(
        sum, zip(*clusters, strict=True)
    )
    return (
        100 * (error_new / mass_new - error_old / mass_old),
        100 * (count_new - count_old) / n,
    )


def compare(rows, before, after, iterations=4000):
    if iterations < 1000 or not rows:
        raise ValueError("Expected records and at least 1000 resamples")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate case ID")
    if len({r["signal_sha256"] for r in rows}) != len(rows):
        raise ValueError("Duplicate PCM in scored examples")
    blocks = [bucket(cluster, before, after) for cluster in session_components(rows)]
    estimate = delta(blocks)
    rng = random.Random(20261230)
    draws = [delta(rng.choices(blocks, k=len(blocks))) for _ in range(iterations)]
    result = {"cases": len(rows), "source_session_groups": len(blocks)}
    for i, name in enumerate(("der_difference_pp", "exact_count_difference_pp")):
        values = sorted(v[i] for v in draws)
        result[name] = {
            "estimate": estimate[i],
            "lower_95": values[int(0.025 * iterations)],
            "upper_95": values[int(0.975 * iterations) - 1],
        }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--before", default="prior")
    parser.add_argument("--after", default="current")
    args = parser.parse_args()
    rows = [
        json.loads(line)
        for path in sorted(args.directory.rglob("speaker-*.jsonl"))
        for line in path.read_text(encoding="utf8").splitlines()
        if line.strip()
    ]
    print(json.dumps(compare(rows, args.before, args.after), indent=2))


if __name__ == "__main__":
    main()
