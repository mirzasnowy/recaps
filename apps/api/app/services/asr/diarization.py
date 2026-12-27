"""Offline speaker turns for normalized uploads. Never use a cross-meeting identity."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from app.observability import get_logger
from app.services.asr.base import AsrSegment

log = get_logger("recaps.speakers")


@dataclass(frozen=True)
class Turn:
    start: int
    end: int
    speaker: int


def detect(samples, directory: Path, threshold: float = 0.76) -> list[Turn]:
    import sherpa_onnx as so

    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(
                model=str(directory / "segmentation.onnx"), window_shift_ratio=0.25
            ),
            num_threads=1,
        ),
        embedding=so.SpeakerEmbeddingExtractorConfig(
            model=str(directory / "embedding.onnx"), num_threads=1
        ),
        clustering=so.FastClusteringConfig(num_clusters=-1, threshold=threshold),
        min_duration_on=0.3,
        min_duration_off=0.3,
    )
    if not config.validate():
        raise ValueError("invalid speaker model configuration")
    engine = so.OfflineSpeakerDiarization(config)
    if engine.sample_rate != 16000:
        raise ValueError("unexpected speaker model rate")
    result = engine.process(samples).sort_by_start_time()
    return [Turn(round(t.start * 1000), round(t.end * 1000), t.speaker) for t in result]


def attribute(segments: list[AsrSegment], turns: list[Turn]) -> None:
    # Both input timelines are sorted. Abstain on silence and ambiguous overlap.
    first = 0
    names: dict[int, str] = {}
    for seg in segments:
        while first < len(turns) and turns[first].end <= seg.start_ms:
            first += 1
        scores: dict[int, int] = defaultdict(int)
        for i in range(first, len(turns)):
            turn = turns[i]
            if turn.start >= seg.end_ms:
                break
            overlap = min(turn.end, seg.end_ms) - max(turn.start, seg.start_ms)
            if overlap > 0:
                scores[turn.speaker] += overlap
        if not scores:
            continue
        winner = max(scores, key=scores.get)
        minimum = max(80, (seg.end_ms - seg.start_ms) * 0.35, sum(scores.values()) * 0.65)
        if scores[winner] < minimum:
            continue
        seg.speaker = names.setdefault(winner, f"Speaker {len(names) + 1}")


def split_by_speaker(wav: str, decoded, directory: str) -> list[AsrSegment]:
    from app.services.asr.engines import _read_samples

    original = [
        AsrSegment(round(s.start * 1000), round(s.end * 1000), s.text.strip())
        for s in decoded
        if s.text.strip()
    ]
    try:
        turns = detect(_read_samples(wav), Path(directory))
        groups = []
        for seg in decoded:
            if not seg.text.strip():
                continue
            words = [
                AsrSegment(round(w.start * 1000), round(w.end * 1000), w.word)
                for w in seg.words or []
            ]
            # Keep the original text when the decoder cannot align all words.
            if (
                not words
                or any(not w.text.strip() or w.end_ms < w.start_ms for w in words)
                or "".join(w.text for w in words).strip() != seg.text.strip()
            ):
                words = [AsrSegment(round(seg.start * 1000), round(seg.end * 1000), seg.text)]
            groups.append(words)
        if not turns or len({t.speaker for t in turns}) > 12:
            log.warning("speakers_inconclusive")
            return original
        attribute([w for words in groups for w in words], turns)
        result = []
        for words in groups:
            # Bridge uncertain words only when both neighbours agree.
            for i in range(1, len(words) - 1):
                if not words[i].speaker and words[i - 1].speaker == words[i + 1].speaker:
                    words[i].speaker = words[i - 1].speaker
            for i, word in enumerate(words):
                if i and word.speaker == result[-1].speaker:
                    result[-1].end_ms = word.end_ms
                    result[-1].text += word.text
                else:
                    result.append(word)
        for seg in result:
            seg.text = seg.text.strip()
        log.info(
            "speakers_finished", assigned=sum(bool(s.speaker) for s in result), segments=len(result)
        )
        return result
    except Exception:
        # An unavailable optional model must not discard an otherwise valid transcript.
        log.warning("speakers_unavailable")
        return original
