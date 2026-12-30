"""Validate every transfer shard and compare paired DER by recording."""

import argparse
import csv
import hashlib
import json
import math
import random
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(directory, commit):
    base = Path(__file__).parent
    manifest = base / "speaker-transfer-v1.json"
    spec = json.loads(manifest.read_bytes())
    expected = {"dev": list(spec["development"]), "id": spec["maleo_test"]}
    expected.update({f"en{i}": spec["notsofar_test"][i::5] for i in range(5)})
    parts, signals, configs = set(), set(), set()
    groups = {"dev": [], "id": [], "en": []}
    rss = []
    for path in sorted(directory.rglob("speaker-transfer.json")):
        receipt = json.loads(path.read_bytes())
        part = receipt["part"]
        if part in parts or part not in expected or receipt["commit"] != commit:
            raise ValueError("Repeated, unknown or stale shard")
        parts.add(part)
        if receipt["spec_sha256"] != digest(manifest) or receipt[
            "script_sha256"
        ] != digest(base / "speaker_transfer.py"):
            raise ValueError("Different source or evaluation list")
        configs.add(
            (receipt["config_sha256"], receipt["model_sha256"], receipt["revision"])
        )
        if (
            receipt["model_sha256"]
            != "c074d86335b3b794f8fa5edc25594558f128bdb3914d27806a3a5a2e44963cb6"
        ):
            raise ValueError("Unexpected checkpoint")
        if (
            receipt["cpu_max"][0] != receipt["cpu_max"][1]
            or receipt["memory_limit_bytes"] != 2300 * 1024**2
            or any(int(receipt["memory_events"][k]) for k in ("oom", "oom_kill"))
        ):
            raise ValueError("Resource guard failed")
        rss.append(receipt["rss_kib"] / 1024)
        rows = receipt["examples"]
        if [r["id"] for r in rows] != expected[part]:
            raise ValueError("Missing, reordered or substituted recording")
        for r in rows:
            if r["signal_sha256"] in signals:
                raise ValueError("Duplicate PCM across shards")
            signals.add(r["signal_sha256"])
            if part == "dev" and spec["development"][r["id"]] != r["signal_sha256"]:
                raise ValueError("Development PCM changed")
            if any(
                r["control"][key] != r["candidate"][key]
                for key in (
                    "speaker_ms",
                    "short_reference",
                    "ref",
                    "overlap_speaker_ms",
                )
            ):
                raise ValueError("Reference mismatch")
            groups["en" if part.startswith("en") else part].append(r)
    if parts != set(expected) or len(signals) != 160 or len(configs) != 1:
        raise ValueError("Incomplete or inconsistent transfer experiment")
    return groups, max(rss)


def errors(s):
    return s["miss_ms"] + s["fa_ms"] + s["conf_ms"]


def metrics(rows, name):
    values = [r[name] for r in rows]

    def total(key):
        return sum(s[key] for s in values)

    def percentile(seq, p):
        return sorted(seq)[math.ceil(p * len(values)) - 1]

    return {
        "der": round(100 * sum(map(errors, values)) / total("speaker_ms"), 3),
        "jer": round(100 * sum(s["jer"] * s["ref"] for s in values) / total("ref"), 3),
        "p90_der": round(100 * percentile([s["der"] for s in values], 0.9), 3),
        "overlap_der": round(
            100 * total("overlap_error_ms") / total("overlap_speaker_ms"), 3
        )
        if total("overlap_speaker_ms")
        else None,
        "exact": sum(s["ref"] == s["hyp"] for s in values),
        "mae": round(sum(abs(s["ref"] - s["hyp"]) for s in values) / len(values), 3),
        "short_found": total("short_found"),
        "short_reference": total("short_reference"),
        "p95_rtf": round(
            percentile(
                [1000 * r[name]["seconds"] / r["duration_ms"] for r in rows], 0.95
            ),
            4,
        ),
        "components_pct": {
            k: round(100 * total(k) / total("speaker_ms"), 3)
            for k in ("miss_ms", "fa_ms", "conf_ms")
        },
    }


def compare(rows):
    # Resample whole recordings, never frames or unpaired model outputs.
    rng = random.Random(102)
    pairs = [
        (errors(r["candidate"]) - errors(r["control"]), r["control"]["speaker_ms"])
        for r in rows
    ]
    deltas = []
    for _ in range(5000):
        sample = rng.choices(pairs, k=len(rows))
        deltas.append(100 * sum(x for x, _ in sample) / sum(y for _, y in sample))
    deltas.sort()
    return {
        "cases": len(rows),
        "audio_seconds": sum(r["duration_ms"] for r in rows) / 1000,
        "control": metrics(rows, "control"),
        "candidate": metrics(rows, "candidate"),
        "improved": sum(d < 0 for d, _ in pairs),
        "worse": sum(d > 0 for d, _ in pairs),
        "paired_der_delta_ci95_pp": [round(deltas[i], 3) for i in (124, 4874)],
    }


def export_cases(path, groups):
    """Keep anonymous paired scores after the workflow artifacts expire."""
    fields = [
        "hyp",
        "miss_ms",
        "fa_ms",
        "conf_ms",
        "jer",
        "short_found",
        "overlap_error_ms",
        "seconds",
    ]
    with path.open("w", newline="", encoding="utf8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(
            [
                "partition",
                "id",
                "signal_sha256",
                "reference_sha256",
                "channel",
                "duration_ms",
                "ref",
                "speaker_ms",
                "overlap_speaker_ms",
                "short_reference",
                *(
                    f"{name}_{key}"
                    for name in ("control", "candidate")
                    for key in fields
                ),
            ]
        )
        for part, rows in groups.items():
            for row in rows:
                control = row["control"]
                writer.writerow(
                    [
                        part,
                        row["id"],
                        row["signal_sha256"],
                        row["reference_sha256"],
                        row["channel"],
                        row["duration_ms"],
                        control["ref"],
                        control["speaker_ms"],
                        control["overlap_speaker_ms"],
                        control["short_reference"],
                        *(
                            row[name][key]
                            for name in ("control", "candidate")
                            for key in fields
                        ),
                    ]
                )


def report(directory, commit, export=None):
    groups, rss = load(directory, commit)
    checks = {}
    for label, rows in groups.items():
        checks[label] = compare(rows)
        if label == "id":
            for category in ("ENT", "MVD"):
                checks[category] = compare(
                    [r for r in rows if r["id"].startswith(category + "_")]
                )
        if label != "dev":
            checks[label + "_2_to_6"] = compare(
                [r for r in rows if 2 <= r["control"]["ref"] <= 6]
            )
            for count in (4, 5, 6):
                selected = [r for r in rows if r["control"]["ref"] == count]
                if selected:
                    checks[f"{label}_{count}"] = compare(selected)
    if export is not None:
        export_cases(export, groups)
    return {"commit": commit, "rss_max_mib": round(rss, 1), "groups": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("commit")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.directory, args.commit, args.export), indent=2))
