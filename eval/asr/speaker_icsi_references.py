"""Prepare anonymous RTTM and word-timed STM from the public ICSI release."""

import argparse
import io
import json
import math
import re
import subprocess
import wave
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen

from speaker_holdout import read_reference, read_word_reference, sha256
from speaker_long_quality import tokens

REPO = "ggfox00000/dia-ICSIMeetingCorpus-all"
REVISION = "e0cf8ffbd8d4e6a876378e68bdba0119b382c9c8"
MIRROR = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}"
TREE = f"https://huggingface.co/api/datasets/{REPO}/tree/{REVISION}/ICSI"
SOURCE = "https://groups.inf.ed.ac.uk/ami/icsi/download/"


def read_url(url):
    with urlopen(url, timeout=20) as response:
        content = response.read(4 * 1024 * 1024 + 1)
    if len(content) > 4 * 1024 * 1024:
        raise ValueError("Expected a small annotation file")
    return content


def annotation_sources(kind, suffix, cases):
    paths = {}
    for item in json.loads(read_url(f"{TREE}/{kind}")):
        match = re.fullmatch(
            rf"ICSI/{kind}/([A-Za-z0-9]+)\.([A-Za-z0-9]+)\.{suffix}\.xml", item["path"]
        )
        if match and match[1] in cases:
            paths.setdefault(match[1], {})[match[2]] = item["path"]
    return paths


def audio_header(uri, stop):
    request = Request(
        uri, headers={"Range": "bytes=0-65535", "Accept-Encoding": "identity"}
    )
    with urlopen(request, timeout=30) as response:
        header = response.read(65536)
    with wave.open(io.BytesIO(header), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()
        return {
            "source_audio_seconds": duration,
            "source_audio_sample_rate": audio.getframerate(),
            "source_audio_channels": audio.getnchannels(),
            "source_window_available": duration >= stop,
        }


def fingerprint_audio(uri, offset, duration):
    with TemporaryDirectory(prefix="recaps-icsi-audio-") as tmp:
        output = Path(tmp) / "normalized.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-threads",
                "1",
                "-ss",
                str(offset),
                "-i",
                uri,
                "-t",
                str(duration),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                "-map_metadata",
                "-1",
                "-fflags",
                "+bitexact",
                str(output),
            ],
            check=True,
            timeout=160,
        )
        with wave.open(str(output), "rb") as audio:
            if audio.getparams()[:4] != (1, 2, 16000, duration * 16000):
                raise ValueError("Normalized PCM does not cover the annotated window")
        return sha256(output)


def clipped_rows(document, kind, start, stop):
    for row in ET.fromstring(document).iter():
        if row.tag.rsplit("}", 1)[-1] != kind:
            continue
        try:
            left, right = float(row.attrib["starttime"]), float(row.attrib["endtime"])
        except (KeyError, ValueError):
            continue
        if not math.isfinite(left) or not math.isfinite(right) or right <= left:
            continue
        if kind == "w" and not start <= (left + right) / 2 < stop:
            continue
        left, right = max(start, left), min(stop, right)
        if right - left >= 0.001:
            yield left - start, right - start, row.text or ""


def prepare(output, case, words, segments, start, duration):
    if not words or words.keys() != segments.keys():
        raise ValueError(f"{case}: missing speaker-aligned words or turns")
    stop = start + duration
    annotated_words, annotated_turns = [], []
    for index, channel in enumerate(sorted(words), 1):
        speaker = f"s{index}"
        for left, right, text in clipped_rows(
            read_url(f"{MIRROR}/{words[channel]}"), "w", start, stop
        ):
            word = " ".join(tokens(text))
            if word:
                annotated_words.append((left, right, speaker, word))
        for left, right, _ in clipped_rows(
            read_url(f"{MIRROR}/{segments[channel]}"), "segment", start, stop
        ):
            annotated_turns.append((left, right, speaker))
    rttm, stm = (output / f"{case}.{ext}" for ext in ("rttm", "stm"))
    rttm.write_text(
        "".join(
            f"SPEAKER {case} 1 {left:.3f} {right - left:.3f} <NA> <NA> {speaker} <NA> <NA>\n"
            for left, right, speaker in sorted(annotated_turns)
        ),
        encoding="utf8",
    )
    stm.write_text(
        "".join(
            f"{case} 1 {speaker} {left:.3f} {right:.3f} <NA> {text}\n"
            for left, right, speaker, text in sorted(annotated_words)
        ),
        encoding="utf8",
    )
    turn_labels, overlap = read_reference(rttm, case, duration)
    word_labels = read_word_reference(stm, case, duration)
    return {
        "id": case,
        "language": "en",
        "source_uri": SOURCE,
        "mirror_revision": REVISION,
        "license": "CC BY 4.0",
        "audio_uri": f"{MIRROR}/Signals/{case}/{case}.interaction.wav",
        "offset_seconds": start,
        "duration_seconds": duration,
        "rttm_sha256": sha256(rttm),
        "stm_sha256": sha256(stm),
        "words": sum(len(text.split()) for _, _, _, text in annotated_words),
        "speech_overlap_seconds": round(overlap, 3),
        "turn_speakers": len(turn_labels),
        "word_speakers": len(word_labels),
        "labels_agree": word_labels == turn_labels,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("cases", nargs="+")
    parser.add_argument("--offset", type=int, default=180)
    parser.add_argument("--duration", type=int, default=900)
    parser.add_argument("--check-audio-header", action="store_true")
    parser.add_argument("--fingerprint-audio", action="store_true")
    args = parser.parse_args()
    cases = set(args.cases)
    if len(cases) != len(args.cases) or not all(
        re.fullmatch(r"[A-Z][a-z]{2}[0-9]{3}", c) for c in cases
    ):
        parser.error("Expected distinct public ICSI recording IDs")
    if args.offset < 0 or not 2 <= args.duration <= 1800:
        parser.error("Expected a nonnegative offset and 2–1800 second clips")
    words = annotation_sources("Words", "words", cases)
    segments = annotation_sources("Segments", "segs", cases)
    if words.keys() != cases or segments.keys() != cases:
        raise ValueError("The pinned mirror is missing annotation files")
    args.output.mkdir(parents=True, exist_ok=True)
    report = []
    for case in sorted(cases):
        try:
            row = prepare(
                args.output,
                case,
                words[case],
                segments[case],
                args.offset,
                args.duration,
            )
            if args.check_audio_header or args.fingerprint_audio:
                row.update(audio_header(row["audio_uri"], args.offset + args.duration))
            if (
                args.fingerprint_audio
                and row["source_window_available"]
                and row["labels_agree"]
                and 2 <= row["turn_speakers"] <= 6
            ):
                row["audio_sha256"] = fingerprint_audio(
                    row["audio_uri"], args.offset, args.duration
                )
        except (
            URLError,
            ValueError,
            wave.Error,
            EOFError,
            TimeoutError,
            ET.ParseError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
        ) as error:
            row = {"id": case, "intake_error": str(error)}
        report.append(row)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
