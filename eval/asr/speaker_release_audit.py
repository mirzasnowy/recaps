"""Combine frozen diarization, word, resource and integration evidence."""

import argparse
import json
import math
import re
from pathlib import Path

from speaker_quality_gate import evaluate, read_receipts

MEMORY_LIMIT = 2300 * 1024 * 1024
IDENTITY = ("commit", "model_sha256", "configuration_sha256")
INTEGRATION = (
    "ci",
    "optional_model_missing",
    "optional_model_failure",
    "rename_per_meeting",
    "exports",
    "citations",
    "account_isolation",
    "short_input",
    "long_input",
    "stereo_input",
    "interrupted_job",
    "silent_input",
    "malformed_input",
)
WORD_LABELS = (
    "eligible_words",
    "matched_exact_words",
    "matched_with_label",
    "matched_with_correct_label",
)


def measurement(row):
    words = row["words"]
    counts = (
        words["text"]["baseline"],
        words["text"]["candidate"],
        words["speaker"]["oracle"],
        words["speaker"]["candidate"],
    )
    ref_sizes = {result["length"] for result in counts}
    if len(ref_sizes) != 1 or any(type(n) is not int or n <= 0 for n in ref_sizes):
        raise ValueError(f"{row['id']}: word metrics use different or empty references")
    for result in counts:
        values = [result[key] for key in ("insertions", "deletions", "substitutions")]
        if any(type(n) is not int or n < 0 for n in values) or result["errors"] != sum(
            values
        ):
            raise ValueError(f"{row['id']}: word metrics contain inconsistent counts")
    for name in ("nonoverlap", "overlap"):
        sample = words[name]
        counts = [sample[key] for key in WORD_LABELS]
        if any(type(n) is not int or n < 0 for n in counts) or counts != sorted(
            counts, reverse=True
        ):
            raise ValueError(f"{row['id']}: impossible {name} word evidence")
    return words


def word_report(rows):
    groups = {}
    for language in ("all", "id", "en", "mixed"):
        samples = [
            measurement(row) for row in rows if language in ("all", row["language"])
        ]
        reference_words = sum(value["text"]["candidate"]["length"] for value in samples)
        group = {}
        for key, variants in (
            ("text", ("baseline", "candidate")),
            ("speaker", ("candidate", "oracle")),
        ):
            for variant in variants:
                group[f"{key}_{variant}_pct"] = (
                    100
                    * sum(value[key][variant]["errors"] for value in samples)
                    / reference_words
                )
        group["matched_words"] = {
            name: {
                key: sum(sample[name][key] for sample in samples) for key in WORD_LABELS
            }
            for name in ("nonoverlap", "overlap")
        }
        group["reference_words"] = reference_words
        groups[language] = group
    return groups


def resource_report(rows, durations):
    rtfs = {"diarization": [], "upload": []}
    peaks = []
    for row in rows:
        sample = row["resource"]
        duration = durations[row["id"]]
        cpu, period = map(int, sample["cpu_max"].split())
        cap, peak = sample["memory_limit_bytes"], sample["peak_bytes"]
        if (
            not math.isfinite(sample["audio_seconds"])
            or abs(sample["audio_seconds"] - duration) > 0.001
            or cpu != period
            or period <= 0
            or type(cap) is not int
            or type(peak) is not int
            or not 0 < peak <= cap <= MEMORY_LIMIT
            or any(sample[key] != 0 for key in ("oom", "oom_kill", "exit_code"))
        ):
            raise ValueError(
                f"{row['id']}: incorrect resource envelope or unsuccessful run"
            )
        peaks.append(peak)
        for stage, ratios in rtfs.items():
            elapsed = sample[f"{stage}_seconds"]
            if not math.isfinite(elapsed) or elapsed <= 0:
                raise ValueError(f"{row['id']}: missing {stage} duration")
            ratios.append(elapsed / duration)

    def p95(values):
        return sorted(values)[math.ceil(len(values) * 0.95) - 1]

    return {
        "cases": len(rows),
        "diarization_rtf_p95": p95(rtfs["diarization"]),
        "upload_rtf_p95": p95(rtfs["upload"]),
        "peak_mib": max(peaks) / 1024**2,
    }


def audit(rows, manifest, proof, integration):
    raw = evaluate(rows)
    blockers = list(raw["blockers"])
    cases = {row["id"]: row for row in manifest["holdout"]}
    for row in rows:
        if row["stm_sha256"] != cases[row["id"]]["stm_sha256"]:
            raise ValueError(f"{row['id']}: mismatched word reference digest")
    words = word_report(rows)
    resources = resource_report(rows, proof["audio_seconds_by_case"])

    group = words["all"]
    if group["text_candidate_pct"] - group["text_baseline_pct"] > 1:
        blockers.append("Word error rate exceeds the baseline by more than one point")
    for language, result in words.items():
        limit = 7 if language == "all" else 10
        if result["speaker_candidate_pct"] - result["speaker_oracle_pct"] > limit:
            blockers.append(f"{language}: speaker error gap exceeds {limit} points")
    nonoverlap = group["matched_words"]["nonoverlap"]
    labeled = nonoverlap["matched_with_label"]
    if not labeled or nonoverlap["matched_with_correct_label"] / labeled < 0.95:
        blockers.append(
            "Correct speaker assignment on labeled non-overlap words below 95%"
        )
    if (
        not nonoverlap["matched_exact_words"]
        or labeled / nonoverlap["matched_exact_words"] < 0.95
    ):
        blockers.append("Speaker label coverage on matched non-overlap words below 95%")
    if not group["matched_words"]["overlap"]["eligible_words"]:
        blockers.append("No word-level overlap measurements")
    if resources["diarization_rtf_p95"] > 0.40 or resources["upload_rtf_p95"] > 1.0:
        blockers.append("P95 real-time factor exceeds the release limit")

    if integration["manifest_sha256"] != proof["manifest_sha256"] or any(
        integration[key] != manifest["frozen"][key] for key in IDENTITY
    ):
        raise ValueError("Integration evidence does not match the frozen audit")
    for key in INTEGRATION:
        entry = integration["checks"].get(key, {})
        if entry.get("result") != "pass" or not entry.get("evidence"):
            blockers.append(f"Integration check missing or unsuccessful: {key}")
    return {
        "release_audit": "fail" if blockers else "pass",
        "blocked_by": blockers,
        "manifest_sha256": proof["manifest_sha256"],
        "raw": raw["groups"],
        "words": words,
        "resources": resources,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("integration", type=Path)
    args = parser.parse_args()
    proof, receipts = read_receipts(args.manifest, args.receipts)
    manifest = json.loads(args.manifest.read_text(encoding="utf8"))
    for key, length in (
        ("commit", 40),
        ("model_sha256", 64),
        ("configuration_sha256", 64),
    ):
        if not re.fullmatch(rf"[0-9a-f]{{{length}}}", manifest["frozen"][key]):
            raise ValueError(f"Invalid frozen {key}")
    integration = json.loads(args.integration.read_text(encoding="utf8"))
    result = audit(receipts, manifest, proof, integration)
    print(json.dumps(result, indent=2))
    if result["release_audit"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
