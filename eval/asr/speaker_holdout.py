"""Validate the source grouping and evidence of an untouched release dataset."""

import argparse
import hashlib
import json
import wave
from collections import Counter
from pathlib import Path


def local_path(base, name):
    candidate = (base / name).resolve(strict=True)
    if not candidate.is_relative_to(base) or not candidate.is_file():
        raise ValueError("A recording or reference is outside the dataset directory")
    return candidate


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read_reference(path, case, duration):
    events = []
    speakers = set()
    for line in path.read_text(encoding="utf8").splitlines():
        values = line.split()
        if not values or values[0] != "SPEAKER":
            continue
        if len(values) < 9 or values[1] != case:
            raise ValueError(f"{case}: RTTM ID differs from the manifest")
        start, span = map(float, values[3:5])
        label = values[7]
        if not 0 <= start < start + span <= duration + 0.002:
            raise ValueError(f"{case}: RTTM interval outside audio")
        events.extend([(start, label, 1), (min(duration, start + span), label, -1)])
        speakers.add(label)
    overlap = last = 0.0
    active = Counter()
    for now, label, delta in sorted(events):
        if len(active) >= 2:
            overlap += now - last
        active[label] += delta
        if not active[label]:
            del active[label]
        last = now
    return speakers, overlap


def read_word_reference(path, case, duration):
    speakers = set()
    for line in path.read_text(encoding="utf8").splitlines():
        if not line.strip() or line.startswith(";;"):
            continue
        values = line.split(maxsplit=6)
        if len(values) != 7 or values[0] != case:
            raise ValueError(f"{case}: invalid STM word reference")
        if not 0 <= float(values[3]) < float(values[4]) <= duration + 0.002:
            raise ValueError(f"{case}: STM interval outside audio")
        if not values[-1].strip():
            raise ValueError(f"{case}: empty STM text")
        speakers.add(values[2])
    return speakers


def validate(manifest_path):
    base = manifest_path.resolve().parent
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    if manifest["version"] != 1:
        raise ValueError("Unsupported dataset manifest version")
    dev = manifest["development"]
    seen_ids, seen_audio = set(), set()
    holdout_sessions = set()
    audio_seconds_by_case = {}
    members = Counter()
    overlap_cases = long_cases = noisy_cases = many_cases = 0
    used = {key: set(dev[key]) for key in ("session_groups", "speaker_pools")}
    if not all(used.values()):
        raise ValueError("Freeze the development session and speaker groups first")
    for row in manifest["holdout"]:
        case = row["id"]
        if manifest.get("frozen", {}).get("model_sha256") == (
            "c074d86335b3b794f8fa5edc25594558f128bdb3914d27806a3a5a2e44963cb6"
        ):
            reject_icsi(row)
        if not case or case in seen_ids:
            raise ValueError("Duplicate or missing recording ID")
        seen_ids.add(case)
        for key, development_groups in used.items():
            groups = set(row[key])
            if not groups or groups & development_groups:
                raise ValueError(f"{case}: {key} cross the holdout boundary")
        sessions = set(row["session_groups"])
        if sessions & holdout_sessions:
            raise ValueError(f"{case}: more than one window from a holdout session")
        holdout_sessions.update(sessions)
        language = row["language"]
        if language not in {"id", "en", "mixed"} or row["speech"] != "natural":
            raise ValueError(f"{case}: holdout includes an ineligible recording")
        if (
            not row["source_uri"]
            or not row["license"]
            or row["reference_kind"] != "human"
        ):
            raise ValueError(f"{case}: missing source permissions or human annotations")

        audio, rttm, stm = (
            local_path(base, row[ext]) for ext in ("audio", "rttm", "stm")
        )
        for kind, path in (("audio", audio), ("rttm", rttm), ("stm", stm)):
            digest = sha256(path)
            if digest != row[f"{kind}_sha256"]:
                raise ValueError(f"{case}: unexpected {kind} hash")
            if kind == "audio":
                if digest in seen_audio:
                    raise ValueError(f"{case}: duplicate audio")
                seen_audio.add(digest)

        with wave.open(str(audio), "rb") as file:
            if file.getparams()[:3] != (1, 2, 16000):
                raise ValueError(f"{case}: evaluation audio is not mono 16 kHz PCM16")
            duration = file.getnframes() / 16000
        if not 2 <= duration <= 1800:
            raise ValueError(f"{case}: duration is outside the release profile")
        audio_seconds_by_case[case] = duration
        speakers, overlap = read_reference(rttm, case, duration)
        if (
            not 2 <= len(speakers) <= 6
            or read_word_reference(stm, case, duration) != speakers
        ):
            raise ValueError(f"{case}: incompatible speaker labels in the references")

        members[language] += 1
        overlap_cases += overlap >= 1.0
        long_cases += duration >= 900
        noisy_cases += row["condition"] in {"distant", "noisy"}
        many_cases += len(speakers) >= 4

    if (
        any(members[language] < 20 for language in ("id", "en", "mixed"))
        or overlap_cases < 20
        or long_cases < 10
        or noisy_cases < 10
        or many_cases < 15
    ):
        raise ValueError(
            f"Holdout coverage incomplete: languages={dict(members)}, overlap={overlap_cases}, "
            f"long={long_cases}, noisy={noisy_cases}, four_or_more={many_cases}"
        )
    double_review = sum(
        row.get("review") == "independently-reviewed" for row in manifest["holdout"]
    )
    if double_review * 5 < len(seen_ids):
        raise ValueError(
            "Independent second review is required on at least 20% of holdout"
        )
    return {
        "manifest_sha256": sha256(manifest_path),
        "cases": len(seen_ids),
        "languages": dict(members),
        "overlap": overlap_cases,
        "long": long_cases,
        "noisy": noisy_cases,
        "four_or_more": many_cases,
        "independently_reviewed": double_review,
        "audio_seconds_by_case": audio_seconds_by_case,
    }


def reject_icsi(row):
    """Exclude known pretraining data even if the local file is renamed."""
    inventory = Path(__file__).with_name("speaker-icsi-candidates.json")
    cases = json.loads(inventory.read_text(encoding="utf8"))["cases"]
    if "icsi" in row["source_uri"].lower() or any(
        row[field] == item[field]
        for item in cases
        for field in ("audio_sha256", "rttm_sha256", "stm_sha256")
    ):
        raise ValueError("ICSI was used to train Nemotron")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.manifest), indent=2))
