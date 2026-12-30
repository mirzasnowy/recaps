"""Measure word drift against AMI word annotations without saving transcript text."""

import argparse
import json
import re
import wave
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile


def tokens(text):
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", text.casefold().replace("’", "'"))


def seam_boundaries(path, seconds):
    """Calculate the same cuts for both arms without decoding the whole file."""
    import numpy as np
    from app.services.asr.long_upload import quiet_boundary_offset

    cuts = []
    start = 0
    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (
            1,
            2,
            16000,
        ):
            raise ValueError("Seam benchmark requires normalized mono PCM16")
        while start + seconds * 16000 < audio.getnframes():
            lookback = start + seconds * 16000 - 24000
            audio.setpos(lookback)
            samples = np.frombuffer(audio.readframes(24000), dtype="<i2").astype(
                np.float32
            )
            samples /= 32768
            start = lookback + quiet_boundary_offset(samples)
            cuts.append(start // 16)
    return cuts


def reference_words(archive, meeting, offset_seconds, duration_seconds):
    start_ms, stop_ms = (
        offset_seconds * 1000,
        (offset_seconds + duration_seconds) * 1000,
    )
    result = []
    with ZipFile(archive) as release:
        for item in release.namelist():
            name = Path(item).name
            if not name.startswith(meeting + ".") or not name.endswith(".words.xml"):
                continue
            for tag in ET.fromstring(release.read(item)).iter():
                if tag.tag.rsplit("}", 1)[-1] != "w":
                    continue
                try:
                    begin = int(float(tag.attrib["starttime"]) * 1000)
                    end = int(float(tag.attrib["endtime"]) * 1000)
                except (ValueError, KeyError, OverflowError):
                    continue
                center = (begin + end) // 2
                if start_ms <= center < stop_ms:
                    result.extend(
                        (center - start_ms, word) for word in tokens(tag.text or "")
                    )
    return sorted(result, key=lambda row: row[0])


def edit_distance(ref, hyp):
    prior = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        row = [i]
        for j, h in enumerate(hyp, 1):
            row.append(min(prior[j] + 1, row[j - 1] + 1, prior[j - 1] + (r != h)))
        prior = row
    return prior[-1]


def diagnostic_word_errors(reference, hypothesis, boundaries, duration_seconds):
    n = (duration_seconds + 29) // 30
    ref_buckets = [[] for _ in range(n)]
    hyp_buckets = [[] for _ in range(n)]
    for items, buckets in ((reference, ref_buckets), (hypothesis, hyp_buckets)):
        for ms, text in sorted(items, key=lambda pair: pair[0]):
            if 0 <= ms < duration_seconds * 1000:
                buckets[ms // 30000].append(text)
    near_boundary = []
    for boundary in boundaries:
        ref = [word for ms, word in reference if abs(ms - boundary) <= 5000]
        hyp = [word for ms, word in hypothesis if abs(ms - boundary) <= 5000]
        near_boundary.append(
            {
                "boundary_ms": boundary,
                "errors": edit_distance(ref, hyp),
                "ref_words": len(ref),
                "hyp_words": len(hyp),
            }
        )
    return {
        "method": "30-second fixed-bin normalized token edit distance",
        "corpus_reference_words": sum(map(len, ref_buckets)),
        "corpus_hypothesis_words": sum(map(len, hyp_buckets)),
        "errors": sum(
            edit_distance(a, b) for a, b in zip(ref_buckets, hyp_buckets, strict=True)
        ),
        "seam_diagnostics": near_boundary,
    }


def paired_results(before, after):
    for key in (
        "recording",
        "wav_sha256",
        "offset_seconds",
        "audio_seconds",
        "window_seconds",
        "cpu_quota",
        "container_memory_limit_bytes",
    ):
        if before[key] != after[key]:
            raise ValueError(f"Baseline and windowed runs differ in {key}")
    if before.get("seed") != after.get("seed"):
        raise ValueError("Baseline and windowed runs have different decoder seeds")
    if before["stage"] != "upload" or after["stage"] not in (
        "windows",
        "windows-context",
        "separate-diarization",
        "feature-blocks",
    ):
        raise ValueError("Expected the full upload before the experimental upload")
    base, trial = (row["word_diagnostic"] for row in (before, after))
    ref_words = base["corpus_reference_words"]
    if ref_words <= 0 or ref_words != trial["corpus_reference_words"]:
        raise ValueError("Both runs must score the same nonempty word reference")
    seam_changes = []
    for original, windowed in zip(
        base["seam_diagnostics"], trial["seam_diagnostics"], strict=True
    ):
        if (original["boundary_ms"], original["ref_words"]) != (
            windowed["boundary_ms"],
            windowed["ref_words"],
        ):
            raise ValueError("Both runs must score the same reference at each seam")
        seam_changes.append(
            {
                "boundary_ms": original["boundary_ms"],
                "reference_words": original["ref_words"],
                "baseline_errors": original["errors"],
                "windowed_errors": windowed["errors"],
            }
        )
    if not seam_changes:
        raise ValueError("The comparison requires measured window boundaries")

    def metrics(row):
        memory = dict(line.split() for line in row["memory_events"].splitlines())
        peak_mib = int(row["container_peak_bytes"]) / 1048576
        cap_mib = int(row["container_memory_limit_bytes"]) / 1048576
        word_errors = row["word_diagnostic"]["errors"]
        return {
            "peak_mib": peak_mib,
            "spare_mib": cap_mib - peak_mib,
            "oom": int(memory["oom"]),
            "oom_kill": int(memory["oom_kill"]),
            "prompted_windows": row.get("prompted_windows", 0),
            "rtf": row["real_time_factor"],
            "fixed_bin_word_errors": word_errors,
            "fixed_bin_error_pct": 100 * word_errors / ref_words,
        }

    return {
        "recording": before["recording"],
        "wav_sha256": before["wav_sha256"],
        "seed": before.get("seed"),
        "trial_stage": after["stage"],
        "same_segment_sha256": before["segment_sha256"] == after["segment_sha256"],
        "same_feature_sha256": (
            before["feature_sha256"] == after["feature_sha256"]
            if "feature_sha256" in before and "feature_sha256" in after
            else None
        ),
        "reference_words": ref_words,
        "baseline": metrics(before),
        "windowed": metrics(after),
        "seams": seam_changes,
    }


def load_meeting(path):
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf8").splitlines()
        if line.strip()
    ]
    (meeting,) = (row for row in rows if row["case"] == "meeting")
    return meeting


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("windowed", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            paired_results(load_meeting(args.baseline), load_meeting(args.windowed)),
            indent=2,
        )
    )
