"""Apply the raw diarization quality gate to a validated holdout manifest."""

import argparse
import json
import math
from pathlib import Path

from speaker_holdout import validate


def evaluate(rows):
    blockers = []
    groups = {}
    for label in ("all", "id", "en", "mixed"):
        scores = [r["score"] for r in rows if label == "all" or r["language"] == label]
        if not scores:
            blockers.append(f"{label}: missing cases")
            continue
        n = len(scores)
        speaker_ms = sum(r["speaker_ms"] for r in scores)
        errors = sum(r["miss_ms"] + r["fa_ms"] + r["conf_ms"] for r in scores)
        der = 100 * errors / speaker_ms
        jer = (
            100
            * sum(r["jer"] * r["ref"] for r in scores)
            / sum(r["ref"] for r in scores)
        )
        count = sum(r["ref"] == r["hyp"] for r in scores) / n
        count_mae = sum(abs(r["ref"] - r["hyp"]) for r in scores) / n
        p90 = (
            100
            * sorted(
                (r["miss_ms"] + r["fa_ms"] + r["conf_ms"]) / r["speaker_ms"]
                for r in scores
            )[math.ceil(0.9 * n) - 1]
        )
        groups[label] = {
            "cases": n,
            "der_pct": der,
            "jer_pct": jer,
            "count_exact_pct": 100 * count,
            "count_mae": count_mae,
            "p90_der_pct": p90,
        }
        for name, value, limit in (
            ("DER", der, 18 if label == "all" else 25),
            ("JER", jer, 35 if label == "all" else 45),
            ("P90 DER", p90, 35),
        ):
            if value > limit:
                blockers.append(f"{label} {name} {value:.2f}% exceeds {limit}%")
        expected = 80 if label == "all" else 70
        if 100 * count < expected:
            blockers.append(
                f"{label} exact count {100 * count:.2f}% is below {expected}%"
            )
        if label == "all" and count_mae > 0.35:
            blockers.append(f"{label} exact count MAE {count_mae:.2f} exceeds 0.35")

    scores = [r["score"] for r in rows]
    controls = [r["control"] for r in rows]
    short_ref = sum(r["short_reference"] for r in scores)
    overlap_mass = sum(r["overlap_speaker_ms"] for r in scores)
    if not short_ref or not overlap_mass:
        blockers.append("The holdout lacks short or overlapping speech")
    else:
        short_recall = sum(r["short_found"] for r in scores) / short_ref
        overlap = 100 * sum(r["overlap_error_ms"] for r in scores) / overlap_mass
        control_overlap = (
            100 * sum(r["overlap_error_ms"] for r in controls) / overlap_mass
        )
        groups["all"].update(
            {
                "short_speaker_recall_pct": 100 * short_recall,
                "overlap_der_pct": overlap,
                "baseline_overlap_der_pct": control_overlap,
            }
        )
        if short_recall < 0.8:
            blockers.append(f"Short-speaker recall {short_recall:.2%} is below 80%")
        if overlap > 40 or overlap > control_overlap + 2:
            blockers.append(
                "Overlap DER exceeds 40% or regresses by more than 2 points"
            )
    return {
        "raw_diarization_gate": "pass" if not blockers else "fail",
        "groups": groups,
        "blockers": blockers,
    }


def read_receipts(manifest, receipts_directory):
    proof = validate(manifest)
    configs = json.loads(manifest.read_text(encoding="utf8"))
    cases = {item["id"]: item for item in configs["holdout"]}
    results = [
        json.loads(line)
        for path in sorted(receipts_directory.glob("*.jsonl"))
        for line in path.read_text(encoding="utf8").splitlines()
        if line.strip()
    ]
    if len(results) != len(cases) or {r["id"] for r in results} != set(cases):
        raise ValueError("Receipts do not cover every holdout case exactly once")
    binding = ("commit", "model_sha256", "configuration_sha256")
    for receipt in results:
        case = cases[receipt["id"]]
        if (
            receipt["manifest_sha256"] != proof["manifest_sha256"]
            or receipt["language"] != case["language"]
            or receipt["audio_sha256"] != case["audio_sha256"]
            or receipt["rttm_sha256"] != case["rttm_sha256"]
            or any(receipt[k] != configs["frozen"][k] for k in binding)
        ):
            raise ValueError(f"{case['id']}: receipt differs from the frozen audit")
        for key in ("ref", "speaker_ms", "overlap_speaker_ms", "short_reference"):
            if receipt["score"][key] != receipt["control"][key]:
                raise ValueError(
                    f"{case['id']}: candidate and control used different references"
                )
    return proof, results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("receipts", type=Path)
    args = parser.parse_args()
    proof, rows = read_receipts(args.manifest, args.receipts)
    result = evaluate(rows)
    print(json.dumps({**result, "manifest": proof}, indent=2))
    if result["raw_diarization_gate"] == "fail":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
