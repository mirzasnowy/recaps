"""Compare Whisper voice-activity settings against annotated meeting words."""

import argparse
import hashlib
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from meeteval.io import SegLST
from meeteval.wer import tcorcwer
from speaker_bench import AMI_MIRROR, RATE, download, excerpt, model_directory, read_ami

ARCHIVE = f"{AMI_MIRROR}/annotations/ami_public_manual_1.6.2.zip"
# Separate meetings in the development set. The release holdout is disjoint.
CASES = ("ES2004b", "IS1009b", "TS3003a", "EN2002a")
START, DURATION = 42, 58
VAD_SETTINGS = {
    "current": {"vad_filter": True},
    "sensitive": {
        "vad_filter": True,
        "vad_parameters": {
            "threshold": 0.35,
            "min_silence_duration_ms": 450,
            "speech_pad_ms": 320,
        },
    },
    "without_vad": {"vad_filter": False},
}


def normalize(text):
    return " ".join(
        re.findall(r"[^\W_]+(?:'[^\W_]+)*", text.casefold().replace("’", "'"))
    )


def ami_words(archive, name, start, duration):
    by_speaker = []
    stem = name + "."
    with ZipFile(archive) as release:
        for item in release.namelist():
            leaf = Path(item).name
            if not leaf.startswith(stem) or not leaf.endswith(".words.xml"):
                continue
            label = leaf.split(".")[1]
            root = ET.fromstring(release.read(item))
            for node in root.iter():
                if node.tag.rsplit("}", 1)[-1] != "w":
                    continue
                if "starttime" not in node.attrib or "endtime" not in node.attrib:
                    continue
                begin, end = (
                    Decimal(node.attrib["starttime"]),
                    Decimal(node.attrib["endtime"]),
                )
                if not begin.is_finite() or not end.is_finite():
                    continue
                if not start <= (begin + end) / 2 < start + duration:
                    continue
                text = normalize(node.text or "")
                if not text or begin >= end:
                    continue
                by_speaker.append(
                    {
                        "session_id": name,
                        "speaker": label,
                        "words": text,
                        "start_time": round(max(Decimal(0), begin - start), 3),
                        "end_time": round(min(Decimal(duration), end - start), 3),
                    }
                )
    if len(by_speaker) < 20 or len({w["speaker"] for w in by_speaker}) < 2:
        raise ValueError(f"{name}: manual word coverage too small")
    return SegLST(sorted(by_speaker, key=lambda w: (w["start_time"], w["end_time"])))


def recognize(audio, model, name, config, *, retry_offset_ms=None):
    segments, _ = model.transcribe(
        audio,
        language="en",
        task="transcribe",
        condition_on_previous_text=retry_offset_ms is None,
        word_timestamps=True,
        beam_size=5,
        **config,
    )
    hypothesis = []
    offset = Decimal(retry_offset_ms or 0) / 1000
    for segment in segments:
        if retry_offset_ms is not None and (
            segment.avg_logprob < -0.85 or segment.no_speech_prob > 0.35
        ):
            continue
        for word in segment.words or ():
            text = normalize(word.word)
            if not text or word.end <= word.start:
                continue
            hypothesis.append(
                {
                    "session_id": name,
                    "speaker": "stream",
                    "words": text,
                    "start_time": Decimal(str(round(word.start, 3))) + offset,
                    "end_time": Decimal(str(round(word.end, 3))) + offset,
                }
            )
    return hypothesis


def missing_spans(turns, observed, duration_ms):
    occupied = sorted(
        (max(0, int(w["start_time"] * 1000) - 150), int(w["end_time"] * 1000) + 150)
        for w in observed
    )
    missing = []
    for turn in turns:
        start, end = max(turn.start, 0), min(turn.end, duration_ms)
        for left, right in occupied:
            if left >= end:
                break
            if right <= start:
                continue
            if left - start >= 1200:
                missing.append((start, left))
            start = max(start, right)
        if end - start >= 1200:
            missing.append((start, end))
    # Prefer well-supported holes and bound retry work regardless of file length.
    selected = []
    budget = min(18000, duration_ms // 3)
    for start, end in sorted(missing, key=lambda gap: gap[1] - gap[0], reverse=True):
        if len(selected) == 3 or budget < 1500:
            break
        stop = min(end, start + 6000, start + budget - 400)
        if stop - start < 1200:
            continue
        selected.append((start, stop))
        budget -= stop - start + 400
    return sorted(selected)


def recover(audio, model, name, observed, models):
    from app.services.asr.diarization import _exclusive_turns, detect

    segments = detect(audio, models, refine_labels=False)
    turns = [t for clips in _exclusive_turns(segments).values() for t in clips]
    stop = len(audio) // 16
    words = list(observed)
    for start, end in missing_spans(turns, observed, stop):
        left, right = max(0, start - 200), min(stop, end + 200)
        decoded = recognize(
            audio[left * 16 : right * 16],
            model,
            name,
            VAD_SETTINGS["without_vad"],
            retry_offset_ms=left,
        )
        for word in decoded:
            center = (word["start_time"] + word["end_time"]) * 500
            if start <= center < end:
                words.append(word)
    return sorted(words, key=lambda word: (word["start_time"], word["end_time"]))


def evaluate(hypothesis, name, reference, elapsed):
    # Missing words count as deletions and hallucinations count as insertions.
    if not hypothesis:
        count = sum(len(w["words"].split()) for w in reference)
        return {
            "time_s": elapsed,
            "errors": count,
            "length": count,
            "deletions": count,
            "insertions": 0,
            "substitutions": 0,
        }

    result = tcorcwer(reference, SegLST(hypothesis), collar=Decimal("0.5"))[name]
    return {
        "time_s": elapsed,
        **{
            attr: int(getattr(result, attr))
            for attr in (
                "errors",
                "length",
                "deletions",
                "insertions",
                "substitutions",
            )
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    if os.environ.get("OMP_NUM_THREADS") != "1":
        raise SystemExit("Use one inference thread")
    from app.services.asr.engines import _get_fw_model

    with (
        TemporaryDirectory(prefix="recaps-asr-probe-") as tmp,
        args.results.open("w", encoding="utf8") as output,
    ):
        root = Path(tmp)
        archive = download(root, "ami-words.zip", ARCHIVE)
        models = model_directory(root)
        model = _get_fw_model()
        for case in CASES:
            pcm, _ = excerpt(read_ami(root, case), START, DURATION)
            audio = pcm.astype("float32") / 32768
            assert len(audio) == DURATION * RATE
            reference = ami_words(archive, case, START, DURATION)
            results = {}
            current_words = []
            for name, config in VAD_SETTINGS.items():
                started = time.monotonic()
                words = recognize(audio, model, case, config)
                results[name] = evaluate(
                    words, case, reference, time.monotonic() - started
                )
                if name == "current":
                    current_words = words
            started = time.monotonic()
            recovered = recover(audio, model, case, current_words, models)
            results["bounded_recovery"] = evaluate(
                recovered,
                case,
                reference,
                results["current"]["time_s"] + time.monotonic() - started,
            )
            output.write(
                json.dumps(
                    {
                        "case": case,
                        "duration": DURATION,
                        "signal_sha256": hashlib.sha256(pcm.tobytes()).hexdigest(),
                        "options": results,
                    }
                )
                + "\n"
            )
            output.flush()
            print(
                case,
                ", ".join(
                    f"{name} {row['errors'] / row['length']:.2%}"
                    for name, row in results.items()
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
