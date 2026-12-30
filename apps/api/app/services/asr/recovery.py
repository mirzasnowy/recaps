"""Retry a bounded amount of detected speech that the first ASR pass missed."""

from dataclasses import dataclass
from math import isfinite

from app.services.asr.base import AsrSegment
from app.services.asr.diarization import Turn, _exclusive_turns


@dataclass(frozen=True)
class RecoveredWord:
    start: float
    end: float
    word: str


@dataclass(frozen=True)
class RecoveredUtterance:
    segment: AsrSegment
    words: list[RecoveredWord]
    offset_ms: int


def missing_speech_spans(
    turns: list[Turn],
    recognized: list[tuple[int, int]],
    duration_ms: int,
    *,
    minimum_gap_ms: int = 1200,
) -> list[tuple[int, int]]:
    """Find a few long holes, with breathing room around the original words."""
    occupied = sorted((max(0, left - 150), right + 150) for left, right in recognized)
    holes: list[tuple[int, int]] = []
    for turn in turns:
        start, end = max(turn.start, 0), min(turn.end, duration_ms)
        for left, right in occupied:
            if left >= end:
                break
            if right <= start:
                continue
            if left - start >= minimum_gap_ms:
                holes.append((start, left))
            start = max(start, right)
        if end - start >= minimum_gap_ms:
            holes.append((start, end))
    selected: list[tuple[int, int]] = []
    budget = min(18000, duration_ms // 3)
    for start, end in sorted(holes, key=lambda span: span[1] - span[0], reverse=True):
        if len(selected) == 3 or budget < min(1500, minimum_gap_ms + 400):
            break
        stop = min(end, start + 6000, start + budget - 400)
        if stop - start < minimum_gap_ms:
            continue
        selected.append((start, stop))
        budget -= stop - start + 400
    return sorted(selected)


def _recognized_intervals(segments, aligned):
    recognized = []
    for segment, row in zip(segments, aligned, strict=True):
        words = getattr(row, "words", None) or ()
        intervals = [
            (round(w.start * 1000), round(w.end * 1000))
            for w in words
            if isfinite(w.start) and isfinite(w.end) and w.start < w.end and w.word.strip()
        ]
        if not intervals or len(intervals) != len(words):
            intervals = [(segment.start_ms, segment.end_ms)]
        recognized.extend(intervals)
    return recognized


def recover_missed_speech(audio, model, language, segments, aligned, turns):
    # Overlapped voices require a separate treatment. The retry uses only
    # stretches where the acoustic pass reports a single active speaker.
    exclusive = [t for group in _exclusive_turns(turns).values() for t in group]
    duration = len(audio) // 16
    recovered = []
    for start, end in missing_speech_spans(
        exclusive, _recognized_intervals(segments, aligned), duration
    ):
        left, right = max(0, start - 200), min(duration, end + 200)
        rows, _ = model.transcribe(
            audio[left * 16 : right * 16],
            language=language,
            task="transcribe",
            condition_on_previous_text=False,
            word_timestamps=True,
            beam_size=5,
            vad_filter=False,
        )
        for row in rows:
            if (
                not isfinite(row.avg_logprob)
                or not isfinite(row.no_speech_prob)
                or row.avg_logprob < -0.85
                or row.no_speech_prob > 0.35
            ):
                continue
            words = []
            for w in row.words or ():
                if not w.word.strip() or not isfinite(w.start) or not isfinite(w.end):
                    continue
                a, b = left + round(w.start * 1000), left + round(w.end * 1000)
                if not 2 * start <= a + b < 2 * end or a >= b:
                    continue
                a, b = max(start, a), min(end, b)
                if a < b:
                    words.append(RecoveredWord((a - left) / 1000, (b - left) / 1000, w.word))
            if words:
                segment = AsrSegment(
                    left + round(words[0].start * 1000),
                    left + round(words[-1].end * 1000),
                    "".join(w.word for w in words).strip(),
                    language=language,
                )
                recovered.append(RecoveredUtterance(segment, words, left))
    return recovered
