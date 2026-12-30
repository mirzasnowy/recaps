"""Compare Whisper voice-activity settings against annotated meeting words."""

import argparse
import hashlib
import json
import os
import re
import time
import wave
import xml.etree.ElementTree as ET
from decimal import Decimal
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from meeteval.io import SegLST
from meeteval.wer import tcorcwer, tcpwer
from speaker_bench import (
    AMI_MIRROR,
    RATE,
    download,
    excerpt,
    model_directory,
    read_ami,
    score_asr,
)
from speaker_word_metrics import matched_word_labels

ARCHIVE = f"{AMI_MIRROR}/annotations/ami_public_manual_1.6.2.zip"
# Separate meetings in the development set. The release holdout is disjoint.
CASES = (
    "ES2004b",
    "IS1009b",
    "TS3003a",
    "EN2002a",
    "ES2004c",
    "ES2004d",
    "IS1009c",
    "IS1009d",
    "TS3003b",
    "TS3003c",
    "EN2002b",
    "EN2002d",
)
START, DURATION = 42, 58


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
    from app.services.asr.recovery import missing_speech_spans

    recognized = [
        (int(w["start_time"] * 1000), int(w["end_time"] * 1000)) for w in observed
    ]
    return missing_speech_spans(turns, recognized, duration_ms)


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
            {"vad_filter": False},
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


def capture_word_attribution(diarization, case):
    observations = []
    word_timing_ids = set()
    align = diarization._aligned_words
    attribute = diarization.attribute

    def observe_aligned(segment, row, offset):
        aligned = align(segment, row, offset)
        word_timing_ids.update(id(token) for token in aligned)
        return aligned

    def observe_labels(tokens, turns):
        attribute(tokens, turns)
        for token in tokens:
            normalized = normalize(token.text)
            if not normalized or token.end_ms <= token.start_ms:
                continue
            observations.append(
                (
                    id(token) in word_timing_ids,
                    {
                        "session_id": case,
                        "speaker": token.speaker or "unassigned",
                        "words": normalized,
                        "start_time": Decimal(token.start_ms) / 1000,
                        "end_time": Decimal(token.end_ms) / 1000,
                    },
                )
            )

    return observations, patch.multiple(
        diarization, _aligned_words=observe_aligned, attribute=observe_labels
    )


def app_route_results(path, pcm, case, reference, speaker_ref, models):
    from app.services.asr import diarization, recovery
    from app.services.asr.engines import (
        FasterWhisperEngine,
        get_settings,
        transcribe_upload,
    )
    from ctranslate2 import set_random_seed

    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", "PCM"))
        file.writeframes(pcm.tobytes())
    engine = FasterWhisperEngine()
    results = {}
    gaps = recovery.missing_speech_spans
    for name, minimum_gap in (
        ("current", None),
        ("bounded_recovery", 1200),
        ("short_gap_recovery", 800),
    ):
        set_random_seed(42)
        observations, capture = capture_word_attribution(diarization, case)
        started = time.monotonic()
        with (
            patch.object(
                get_settings(), "diarization_speech_recovery", minimum_gap is not None
            ),
            patch.object(
                recovery,
                "missing_speech_spans",
                partial(gaps, minimum_gap_ms=minimum_gap)
                if minimum_gap is not None
                else gaps,
            ),
            capture,
        ):
            rows = transcribe_upload(str(path), "en", engine, speakers=str(models))
        elapsed = time.monotonic() - started
        hypothesis = [
            {
                "session_id": case,
                "speaker": "stream",
                "words": normalized,
                "start_time": Decimal(row.start_ms) / 1000,
                "end_time": Decimal(row.end_ms) / 1000,
            }
            for row in rows
            if row.end_ms > row.start_ms and (normalized := normalize(row.text))
        ]
        results[name] = {
            **evaluate(hypothesis, case, reference, elapsed),
            "speaker_intervals": score_asr(speaker_ref, rows, len(pcm) // 16, elapsed),
        }
        # Capture values before the same segments are combined for presentation.
        # Fallback at segment granularity is explicitly counted as such.
        if not observations:
            raise ValueError(f"{case}: upload has no speaker attribution observations")
        attributed = [value for _, value in observations]
        label_score = tcpwer(reference, SegLST(attributed), collar=Decimal("0.5"))[case]
        words_total = sum(len(value["words"].split()) for value in attributed)
        results[name]["speaker_word_metrics"] = {
            **matched_word_labels(reference, observations, speaker_ref),
            "overlap": matched_word_labels(
                reference, observations, speaker_ref, overlap=True
            ),
            "tcp_errors": int(label_score.errors),
            "reference_words": int(label_score.length),
            "observed_words": words_total,
            "observed_with_word_timing": sum(
                len(value["words"].split()) for known, value in observations if known
            ),
            "observed_with_label": sum(
                len(value["words"].split())
                for value in attributed
                if value["speaker"] != "unassigned"
            ),
        }
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("--app-route", action="store_true")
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
            for offset in (START, 130):
                reference = ami_words(archive, case, offset, DURATION)
                if len(reference) >= 20 and len({w["speaker"] for w in reference}) >= 2:
                    break
            else:
                raise ValueError(f"{case}: manual word coverage too small")
            pcm, speaker_ref = excerpt(read_ami(root, case), offset, DURATION)
            audio = pcm.astype("float32") / 32768
            assert len(audio) == DURATION * RATE
            if args.app_route:
                results = app_route_results(
                    root / "probe.wav", pcm, case, reference, speaker_ref, models
                )
            else:
                started = time.monotonic()
                current_words = recognize(audio, model, case, {"vad_filter": True})
                results = {
                    "current": evaluate(
                        current_words, case, reference, time.monotonic() - started
                    )
                }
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
                        "app_route": args.app_route,
                        "offset_s": offset,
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
