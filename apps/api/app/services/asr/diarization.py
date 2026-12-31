"""Offline speaker turns for normalized uploads. Never use a cross-meeting identity."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from app.observability import get_logger
from app.services.asr.base import AsrSegment

log = get_logger("recaps.speakers")


@dataclass(frozen=True)
class Turn:
    start: int
    end: int
    speaker: int


class SupportedTurns(list[Turn]):
    """Other consumers always see the original, high-confidence turns."""

    def __init__(self, primary: list[Turn], supported: list[Turn]):
        super().__init__(primary)
        self.supported = supported


def detect(samples, directory: Path, threshold: float = 0.76, *,
           refine_labels: bool = True,
           min_duration_on: float = 0.3,
           min_duration_off: float = 0.3,
           cluster_count: int = -1) -> list[Turn]:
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
        clustering=so.FastClusteringConfig(num_clusters=cluster_count, threshold=threshold),
        min_duration_on=min_duration_on,
        min_duration_off=min_duration_off,
    )
    if not config.validate():
        raise ValueError("invalid speaker model configuration")
    engine = so.OfflineSpeakerDiarization(config)
    if engine.sample_rate != 16000:
        raise ValueError("unexpected speaker model rate")
    result = engine.process(samples).sort_by_start_time()
    turns = [Turn(round(t.start * 1000), round(t.end * 1000), t.speaker) for t in result]
    del result, engine
    if not refine_labels:
        return turns
    try:
        return refine(samples, directory, turns)
    except Exception:
        log.warning("speaker_refinement_unavailable")
        return turns


def _consolidate(turns: list[Turn], vectors: dict) -> list[Turn]:
    """Join fragmented labels with acoustic support, never from the expected count."""
    groups = defaultdict(list)
    for t in turns:
        groups[t.speaker].append(t)
    duration = {k: sum(t.end - t.start for t in g) for k, g in groups.items()}
    total = sum(duration.values())
    order = sorted(groups, key=lambda k: -duration[k])
    # Compare to fixed anchors. A short fragment must not bridge two identities.
    anchors = []
    mapping = {}
    for k in order:
        mapping[k] = k
        if k not in vectors:
            continue
        short = duration[k] < min(20000, total * 0.05)
        candidates = []
        for anchor in anchors:
            similarity = float(vectors[anchor] @ vectors[k])
            if similarity < (0.54 if short else 0.78):
                continue
            # Consistent simultaneous speech is evidence against a merge.
            shared = sum(
                max(0, min(a.end, b.end) - max(a.start, b.start))
                for a in groups[k] for b in groups[anchor]
            )
            if shared < (0.65 if short else 0.2) * duration[k]:
                candidates.append((similarity, anchor))
        if candidates:
            winner = max(candidates, key=lambda item: (item[0], duration[item[1]]))[1]
            mapping[k] = winner
            groups[winner].extend(groups[k])
        else:
            anchors.append(k)
    merged = []
    for label in dict.fromkeys(mapping.values()):
        for t in sorted(groups[label], key=lambda t: t.start):
            if merged and merged[-1].speaker == label and merged[-1].end >= t.start:
                merged[-1] = Turn(merged[-1].start, max(merged[-1].end, t.end), label)
            else:
                merged.append(Turn(t.start, t.end, label))
    return sorted(merged, key=lambda t: t.start)


def _voice(extractor, clip):
    import numpy as np

    stream = extractor.create_stream()
    stream.accept_waveform(16000, clip)
    stream.input_finished()
    vector = np.asarray(extractor.compute(stream))
    norm = np.linalg.norm(vector)
    return vector / norm if np.isfinite(norm) and norm > 0 else None


def _exclusive_turns(turns: list[Turn]) -> dict[int, list[Turn]]:
    """Return intervals containing exactly one detected speaker."""
    events = [
        event for turn in turns if turn.end > turn.start
        for event in ((turn.start, turn.speaker, 1), (turn.end, turn.speaker, -1))
    ]
    groups: dict[int, list[Turn]] = defaultdict(list)
    active: Counter[int] = Counter()
    previous = 0
    for now, speaker, delta in sorted(events):
        if now > previous and len(active) == 1:
            current = next(iter(active))
            group = groups[current]
            if group and group[-1].end == previous:
                group[-1] = Turn(group[-1].start, now, current)
            else:
                group.append(Turn(previous, now, current))
        active[speaker] += delta
        if not active[speaker]:
            del active[speaker]
        previous = now
    return groups


def _short_turns(samples, turns, extractor):
    """Look for returning voices lost by a short recording's global clusterer."""
    import numpy as np

    # Supplement neural boundaries only for clean recordings with real pauses.
    frames = samples[:len(samples) // 160 * 160].reshape(-1, 160)
    power = np.sqrt(np.mean(frames ** 2, axis=1))
    floor, level = np.percentile(power, (10, 95))
    if level < 0.002 or floor >= level * 0.015:
        return turns
    active = np.flatnonzero(power > max(level * 0.019, 0.00035))
    if not len(active):
        return turns
    windows = []
    for span in np.split(active, np.flatnonzero(np.diff(active) >= 16) + 1):
        left, right = int(span[0]) * 10, int(span[-1]) * 10 + 10
        if right - left < 600:
            continue
        cuts = [left]
        for t in turns:
            if cuts[-1] + 1300 < t.start < right - 1300:
                cuts.append(t.start)
        cuts.append(right)
        windows.extend(zip(cuts, cuts[1:], strict=False))
    if not 3 <= len(windows) <= 36:
        return turns
    vectors = [_voice(extractor, samples[a * 16:b * 16]) for a, b in windows]
    if any(v is None for v in vectors):
        return turns
    matrix = np.stack(vectors)
    scores = matrix @ matrix.T
    groups = [[i] for i in range(len(windows))]
    # Average-link clustering. Only retain a fine split when the voice recurs
    # or has substantial support. Bound the work by the window cap above.
    while len(groups) > 1:
        pairs = []
        for i, a in enumerate(groups):
            for j, b in enumerate(groups[:i]):
                affinity = float(scores[np.ix_(a, b)].mean())
                pairs.append((affinity, i, j))
        affinity, i, j = max(pairs)
        if affinity < 0.74:
            break
        groups[j].extend(groups.pop(i))
    for group in sorted(groups, key=len):
        if len(group) > 1:
            continue
        k = group[0]
        confidence, target = max(
            ((float(scores[k, b].mean()), b) for b in groups if b is not group),
            default=(0, None),
        )
        if confidence >= 0.48:
            target.extend(group)
            groups.remove(group)
    # Two fragments separated by a hesitation can look like two people when
    # each contains only a few syllables. Require adjacent, acoustically close
    # groups and a weak fragment. Never merge two well-supported voices.
    for group in sorted(groups, key=lambda g: sum(windows[i][1] - windows[i][0] for i in g)):
        if max(windows[i][1] - windows[i][0] for i in group) >= 2500:
            continue
        candidates = []
        for other in groups:
            if other is group:
                continue
            adjacent = any(
                abs(i - j) == 1 and windows[max(i, j)][0] - windows[min(i, j)][1] <= 400
                for i in group for j in other
            )
            if adjacent:
                candidates.append((float(scores[np.ix_(group, other)].mean()), other))
        if candidates:
            affinity, target = max(candidates)
            if affinity >= 0.48:
                target.extend(group)
                groups.remove(group)
    labels = {k: idx for idx, group in enumerate(groups) for k in group}
    if not _supported_resegmentation(windows, groups, scores, turns):
        return turns
    return [Turn(a, b, labels[i]) for i, (a, b) in enumerate(windows)]


def _supported_resegmentation(windows, groups, scores, original: list[Turn]) -> bool:
    """Only replace neural turns when a recurring extra voice is well supported."""
    import numpy as np

    initial_count = len({turn.speaker for turn in original})
    if len(groups) != initial_count + 1 or len(groups) > 12:
        return False
    if sum(right - left for left, right in windows) > 1.15 * sum(
        turn.end - turn.start for turn in original
    ):
        return False

    for group in groups:
        duration = sum(windows[idx][1] - windows[idx][0] for idx in group)
        if len(group) < 2 or duration < 2200:
            # A brief isolated syllable does not establish a new voice. The
            # original neural segmentation can still report such a guest.
            return False
        within = scores[np.ix_(group, group)]
        cohesion = float((within.sum() - np.trace(within)) / (len(group) * (len(group) - 1)))
        nearest = max(
            float(scores[np.ix_(group, other)].mean())
            for other in groups
            if other is not group
        )
        if cohesion < 0.61 or cohesion - nearest < 0.16:
            return False
    return True


def refine(samples, directory: Path, turns: list[Turn]) -> list[Turn]:
    """Build short-lived speaker prototypes only inside this meeting."""
    import numpy as np
    import sherpa_onnx as so

    labels = {t.speaker for t in turns}
    if not 1 <= len(labels) <= 12:
        return turns
    extractor = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(
        model=str(directory / "embedding.onnx"), num_threads=1,
    ))
    if len(samples) <= 90 * 16000:
        revised = _short_turns(samples, turns, extractor)
        if revised is not turns:
            return revised
    vectors = {}
    for label in sorted(labels):
        group = sorted((t for t in turns if t.speaker == label),
                       key=lambda t: t.start - t.end)
        voice = np.concatenate([
            samples[t.start * 16:min(t.end, t.start + 4800) * 16] for t in group[:6]
        ])
        if len(voice) < 16000:
            continue
        vector = _voice(extractor, voice)
        if vector is not None:
            vectors[label] = vector
    return _consolidate(turns, vectors)



def bridge_words(words: list[AsrSegment], spans: list[list[Turn]]) -> None:
    """A single acoustic turn must span both anchors and the entire gap."""
    first = 0
    while first < len(words):
        if words[first].speaker:
            first += 1
            continue
        end = first + 1
        while end < len(words) and not words[end].speaker:
            end += 1
        left, first = first - 1, end
        if left < 0 or end == len(words):
            continue
        before, after = words[left], words[end]
        if before.speaker != after.speaker or after.start_ms - before.end_ms > 1500:
            continue
        if any(
            not 0 <= words[i+1].start_ms - words[i].end_ms <= 120
            or words[i].text.rstrip().endswith((".", "!", "?", "…"))
            for i in range(left, end)
        ):
            continue
        # Require unambiguous neighbors. Even a matching speaker on both
        # sides must not bridge a pause or an intervening solo response.
        if len(spans[left]) != 1 or len(spans[end]) != 1:
            continue
        if spans[left][0] is not spans[end][0]:
            continue
        if any(len(spans[i]) != 2 for i in range(left + 1, end)):
            continue
        for i in range(left + 1, end):
            words[i].speaker = before.speaker


def attribute(segments: list[AsrSegment], turns: list[Turn], *,
              aligned_groups: list[list[AsrSegment]] | None = None) -> None:
    # Both input timelines are sorted. Abstain on silence and ambiguous overlap.
    first = 0
    names: dict[int, str] = {}
    spans: list[list[Turn]] = []
    for seg in segments:
        if aligned_groups is not None:
            spans.append([])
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
                if aligned_groups is not None:
                    spans[-1].append(turn)
        if not scores:
            continue
        winner = max(scores, key=scores.get)
        duration = seg.end_ms - seg.start_ms
        minimum = max(min(80, duration), duration * 0.35, sum(scores.values()) * 0.65)
        if scores[winner] < minimum:
            continue
        seg.speaker = names.setdefault(winner, f"Speaker {len(names) + 1}")
    if aligned_groups is not None:
        offset = 0
        for group in aligned_groups:
            # A failed word alignment becomes a one-element group. Never
            # bridge between independent Whisper rows or language windows.
            if len(group) >= 3:
                bridge_words(group, spans[offset:offset + len(group)])
            offset += len(group)
    if isinstance(turns, SupportedTurns):
        _fill_solo_evidence(segments, turns.supported, names)


def _fill_solo_evidence(words, turns, names):
    # Never replace a primary label or create an identity from weak evidence.
    first = 0
    for word in words:
        duration = word.end_ms - word.start_ms
        if word.speaker or not 0 < duration <= 900 or len(word.text.split()) != 1:
            continue
        while first < len(turns) and turns[first].end <= word.start_ms:
            first += 1
        support = defaultdict(int)
        for i in range(first, len(turns)):
            turn = turns[i]
            if turn.start >= word.end_ms:
                break
            span = min(turn.end, word.end_ms) - max(turn.start, word.start_ms)
            if span > 0:
                support[turn.speaker] += span
        if len(support) == 1:
            label, covered = next(iter(support.items()))
            if label in names and covered >= max(min(80, duration), duration * 0.5):
                word.speaker = names[label]


def _aligned_words(segment: AsrSegment, row, offset: int) -> list[AsrSegment]:
    raw = getattr(row, "words", None) or ()
    if not raw or "".join(word.word for word in raw).strip() != segment.text:
        return []

    words = []
    prefix = ""
    for word in raw:
        finite = isfinite(word.start) and isfinite(word.end)
        start = max(segment.start_ms, offset + round(word.start * 1000)) if finite else 0
        end = min(segment.end_ms, offset + round(word.end * 1000)) if finite else 0
        if end <= start or not word.word.strip():
            if any(character.isalnum() for character in word.word):
                return []
            # Punctuation with no duration carries text without extending the
            # adjacent word's timestamp or creating another speaker turn.
            if words:
                words[-1].text += word.word
            else:
                prefix += word.word
            continue
        words.append(AsrSegment(start, end, prefix + word.word, language=segment.language))
        prefix = ""
    if not words:
        return []

    for first, second in zip(words, words[1:], strict=False):
        overlap = first.end_ms - second.start_ms
        if overlap <= 0:
            continue
        # Reconcile small alignment overlaps inside the observed intervals.
        # Ambiguous or reversed timing still falls back to the original row.
        boundary = (first.end_ms + second.start_ms) // 2
        if overlap > 60 or not first.start_ms < boundary < second.end_ms:
            return []
        first.end_ms = second.start_ms = boundary
    return words


def label_upload(samples, original: list[AsrSegment], aligned, directory: str, *,
                 turns=None) -> list[AsrSegment]:
    """Assign one recording-wide identity space, even across mixed ASR windows."""
    try:
        if turns is None:
            turns = detect(samples, Path(directory))
        if not turns or len({t.speaker for t in turns}) > 12:
            log.warning("speakers_inconclusive")
            return original
        groups = []
        for segment, (row, offset) in zip(original, aligned, strict=True):
            words = _aligned_words(segment, row, offset)
            if not words:
                # Failed alignment must never truncate the original text or change its language.
                words = [AsrSegment(segment.start_ms, segment.end_ms, segment.text,
                                    language=segment.language)]
            groups.append(words)
        from app.config import get_settings

        tokens = [w for words in groups for w in words]
        if get_settings().diarization_word_continuity:
            attribute(tokens, turns, aligned_groups=groups)
        else:
            attribute(tokens, turns)
        result = []
        for words in groups:
            for i, word in enumerate(words):
                if (
                    i and word.speaker == result[-1].speaker
                    and word.start_ms - result[-1].end_ms <= 300
                ):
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
        log.warning("speakers_unavailable")
        return original
