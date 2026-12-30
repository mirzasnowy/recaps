"""Compare mono and two separated streams on fixed natural overlap windows."""

import argparse
import hashlib
import json
import time
from decimal import Decimal
from pathlib import Path

import numpy as np
import torch
from faster_whisper import WhisperModel
from huggingface_hub import snapshot_download
from meeteval.io import SegLST
from meeteval.wer import tcorcwer
from speaker_long_quality import tokens
from speaker_transfer import prepare
from torchaudio.functional import resample
from torchaudio.models import conv_tasnet_base

CASES = ("MTG_32005", "MTG_32007")
RATE = 16000
WINDOW_MS = 6000
COLLAR = Decimal("0.5")
MODEL = "Systran/faster-whisper-small"
REVISION = "536b0662742c02347bc0e980a01041f333bce120"


def timed_words(text, start, end, speaker, case):
    if end <= start:
        return []
    return [
        {
            "session_id": case,
            "speaker": speaker,
            "words": term,
            "start_time": Decimal(start) / 1000,
            "end_time": Decimal(end) / 1000,
        }
        for term in tokens(text)
    ]


def fixed_windows(metadata, stop_ms, case):
    words = [
        (
            text,
            round(float(start) * 1000),
            round(float(end) * 1000),
            str(entry["speaker_id"]),
        )
        for entry in metadata
        for text, start, end in entry["word_timing"]
        if tokens(text)
    ]
    for left in range(0, stop_ms - WINDOW_MS + 1, WINDOW_MS):
        right = left + WINDOW_MS
        local = [
            (text, max(start, left), min(end, right), who)
            for text, start, end, who in words
            if 2 * left <= start + end < 2 * right
        ]
        speakers = {who for _, _, _, who in local}
        if (
            len(speakers) != 2
            or min(sum(w == who for _, _, _, w in local) for who in speakers) < 4
        ):
            continue
        a, b = sorted(speakers)
        first = [(start, end) for _, start, end, who in local if who == a]
        second = [(start, end) for _, start, end, who in local if who == b]
        overlap = sum(
            max(0, min(t, v) - max(s, u)) for s, t in first for u, v in second
        )
        if overlap < 750:
            continue
        reference = [
            word
            for text, start, end, who in local
            for word in timed_words(text, start - left, end - left, who, case)
        ]
        if reference:
            yield left, reference


def recognized(model, samples, speaker, case):
    segments, _ = model.transcribe(
        samples,
        language="en",
        task="transcribe",
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
        temperature=0.0,
        beam_size=5,
    )
    return [
        word
        for segment in segments
        for slot in segment.words or []
        for word in timed_words(
            slot.word, round(slot.start * 1000), round(slot.end * 1000), speaker, case
        )
    ]


def errors(reference, hypothesis, case):
    if not hypothesis:
        return len(reference)
    outcome = tcorcwer(SegLST(reference), SegLST(hypothesis), collar=COLLAR)[case]
    return int(outcome.errors)


def rms(signal):
    return float(np.sqrt(np.mean(np.square(signal))))


def gain(signal):
    # Target moderate speech level without clipping or greatly amplifying noise.
    peak = float(np.max(np.abs(signal)))
    return signal * min(0.06 / max(rms(signal), 1e-6), 0.9 / max(peak, 1e-6), 12.0)


def compare(case, root, asr, separator):
    source = np.fromfile(root / (case + ".pcm"), dtype="<i2")
    meta = json.loads((root / (case + ".json")).read_bytes())
    rows = []
    for start, reference in fixed_windows(meta, len(source) // 16, case):
        raw = source[start * 16 : (start + WINDOW_MS) * 16]
        mono = raw.astype(np.float32) / 32768.0
        begin = time.monotonic()
        baseline = recognized(asr, mono, "mono", case)
        control_rtf = (time.monotonic() - begin) * 1000 / WINDOW_MS
        balanced = gain(mono)
        balanced_mono = recognized(asr, balanced, "mono", case)
        begin = time.monotonic()
        with torch.inference_mode():
            model_input = resample(torch.from_numpy(balanced), RATE, 8000)
            streams = separator(model_input[None, None])[0]
            separated = resample(streams, 8000, RATE).numpy()
        hypothesis = [
            word
            for index, stream in enumerate(separated)
            for word in recognized(asr, gain(stream), f"stream-{index}", case)
        ]
        candidate_rtf = (time.monotonic() - begin) * 1000 / WINDOW_MS
        rows.append(
            {
                "meeting": case,
                "start_ms": start,
                "pcm_sha256": hashlib.sha256(raw.tobytes()).hexdigest(),
                "reference_words": len(reference),
                "mono_errors": errors(reference, baseline, case),
                "gain_mono_errors": errors(reference, balanced_mono, case),
                "separated_errors": errors(reference, hypothesis, case),
                "source_rms": rms(mono),
                "separated_rms": [rms(stream) for stream in separated],
                "mono_words": len(baseline),
                "separated_words": len(hypothesis),
                "mono_rtf": control_rtf,
                "separated_rtf": candidate_rtf,
            }
        )
        if len(rows) == 4:
            break
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.root, CASES, model_cache=False)
        snapshot_download(
            MODEL,
            revision=REVISION,
            local_dir=args.root / "whisper",
            allow_patterns=["*.json", "*.txt", "model.bin"],
        )
        return
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    with args.checkpoint.open("rb") as file:
        model_hash = hashlib.file_digest(file, "sha256").hexdigest()
    if model_hash != "ddf97d8341f616c6d8d1a4b20dd51042760392c6543e9eaac276c9f96eba0f0e":
        raise ValueError("Unexpected overlap checkpoint")
    separator = conv_tasnet_base(num_sources=2)
    separator.load_state_dict(
        torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    )
    separator.eval()
    asr = WhisperModel(
        str(args.root / "whisper"), device="cpu", compute_type="int8", cpu_threads=1
    )
    rows = [row for case in CASES for row in compare(case, args.root, asr, separator)]
    cgroup = Path("/sys/fs/cgroup")
    events = dict(
        line.split() for line in (cgroup / "memory.events").read_text().splitlines()
    )
    totals = {
        case: {
            metric: sum(row[metric] for row in rows if row["meeting"] == case)
            for metric in (
                "reference_words",
                "mono_errors",
                "gain_mono_errors",
                "separated_errors",
            )
        }
        for case in CASES
    }
    cpu = (cgroup / "cpu.max").read_text().split()
    memory_limit = int((cgroup / "memory.max").read_text())
    baseline_error = sum(group["mono_errors"] for group in totals.values())
    balanced_error = sum(group["gain_mono_errors"] for group in totals.values())
    candidate_error = sum(group["separated_errors"] for group in totals.values())
    screen = (
        len(rows) == 8
        and baseline_error > 0
        and 100 * candidate_error <= 90 * min(baseline_error, balanced_error)
        and all(
            group["separated_errors"]
            <= min(group["mono_errors"], group["gain_mono_errors"])
            for group in totals.values()
        )
        and max(row["separated_rtf"] for row in rows) <= 1
        and events["oom"] == events["oom_kill"] == "0"
        and memory_limit == 2300 * 1024**2
        and cpu[0] == cpu[1]
    )
    summary = {
        "windows": rows,
        "totals": totals,
        "model_sha256": model_hash,
        "separated_input_and_output_gain": True,
        "cpu_max": cpu,
        "memory_limit": memory_limit,
        "peak_bytes": int((cgroup / "memory.peak").read_text()),
        "oom_kill": int(events["oom_kill"]),
        "oom": int(events["oom"]),
        "word_screen_passed": screen,
    }
    args.receipt.write_text(json.dumps(summary), encoding="utf8")
    if len(rows) != 8:
        raise SystemExit("Expected four qualifying windows from each meeting")


if __name__ == "__main__":
    main()
