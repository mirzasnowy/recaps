"""Experimental linking of short local diarization windows inside one recording."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment
from speaker_scores import Turn

FRAME_MS = 80
SAMPLES_PER_FRAME = 1280
CORE = 250
CONTEXT = 25
MAX_SPEAKERS = 12


@dataclass
class LocalSpeaker:
    window: int
    full_turns: list[Turn]
    core_turns: list[Turn]
    embedding: np.ndarray | None


def temporal_overlap(a, b, left, right):
    intersection = sum(
        max(0, min(x.end, y.end, right) - max(x.start, y.start, left))
        for x in a
        for y in b
    )
    span_a = sum(max(0, min(t.end, right) - max(t.start, left)) for t in a)
    span_b = sum(max(0, min(t.end, right) - max(t.start, left)) for t in b)
    return intersection, intersection / max(1, span_a + span_b - intersection)


def embedding(extractor, pcm, strong):
    indices = np.flatnonzero(np.diff(np.r_[False, strong, False]))
    spans = [
        (int(a), int(b))
        for a, b in zip(indices[::2], indices[1::2], strict=True)
        if b - a >= 6
    ]
    clips = [
        pcm[a * SAMPLES_PER_FRAME : min(b, a + 60) * SAMPLES_PER_FRAME]
        for a, b in sorted(spans, key=lambda pair: pair[1] - pair[0], reverse=True)[:4]
    ]
    if not clips or sum(len(clip) for clip in clips) < 16000:
        return None
    stream = extractor.create_stream()
    stream.accept_waveform(16000, np.concatenate(clips))
    stream.input_finished()
    vector = np.asarray(extractor.compute(stream), dtype=np.float32)
    norm = np.linalg.norm(vector)
    return vector / norm if norm > 0 and np.isfinite(norm) else None


def match_window(local, vectors, anchors, previous, shared_start, shared_end):
    seen = sorted(anchors)
    current = sorted(local)
    if not seen or not current:
        return {}
    qualified = np.zeros((len(current), len(seen)), dtype=np.float32)
    for i, slot in enumerate(current):
        for j, name in enumerate(seen):
            ms, overlap = temporal_overlap(
                local[slot], previous.get(name, []), shared_start, shared_end
            )
            if ms >= 320 and overlap >= 0.38:
                qualified[i, j] = 1 + overlap
                continue
            vector, profile = vectors[slot], anchors[name]
            if vector is not None and profile is not None:
                similarity = float(vector @ profile)
                if similarity >= 0.62:
                    qualified[i, j] = similarity

    source, dest = linear_sum_assignment(qualified, maximize=True)
    return {
        current[i]: seen[j]
        for i, j in zip(source, dest, strict=True)
        if qualified[i, j] > 0
        and (
            qualified[i, j] >= 1.0
            or qualified[i, j]
            >= max((qualified[i, k] for k in range(len(seen)) if k != j), default=0.0)
            + 0.06
        )
    }


def consolidate_profiles(turns, anchors, witnesses):
    """Join separated fragments only when no local window heard both identities."""
    duration = {}
    for turn in turns:
        duration[turn.speaker] = duration.get(turn.speaker, 0) + turn.end - turn.start
    ranked = sorted(duration, key=lambda label: (-duration[label], label))
    merged = {}
    for label in ranked:
        vector = anchors[label]
        if vector is None:
            continue
        candidates = []
        for earlier, canonical in merged.items():
            if canonical != earlier:
                continue
            prototype = anchors[earlier]
            if prototype is None or witnesses[label] & witnesses[earlier]:
                continue
            similarity = float(vector @ prototype)
            threshold = 0.61 if duration[label] <= 4000 else 0.72
            if similarity >= threshold:
                candidates.append((similarity, earlier))
        candidates.sort(reverse=True)
        if candidates and (
            len(candidates) < 2 or candidates[0][0] - candidates[1][0] >= 0.08
        ):
            _, winner = candidates[0]
            merged[label] = winner
            witnesses[winner].update(witnesses[label])
        else:
            merged[label] = label
    return [Turn(t.start, t.end, merged.get(t.speaker, t.speaker)) for t in turns]


def link_recording(
    speakers,
    *,
    core_frames=CORE,
    merge_nonoverlap=False,
    identity_threshold=0.69,
    same_window_threshold=0.75,
):
    """Link the strongest agreements while keeping each window's voices distinct."""
    edges = []
    for i, first in enumerate(speakers):
        for j, second in enumerate(speakers[:i]):
            distance = first.window - second.window
            if distance == 0 and not merge_nonoverlap:
                continue
            both = first.embedding is not None and second.embedding is not None
            identity = float(first.embedding @ second.embedding) if both else 0.0
            if distance == 1:
                boundary = first.window * core_frames * FRAME_MS
                context = CONTEXT * FRAME_MS
                shared, iou = temporal_overlap(
                    first.full_turns,
                    second.full_turns,
                    boundary - context,
                    boundary + context,
                )
                if shared >= 320 and iou >= 0.38 and (not both or identity >= 0.45):
                    edges.append((2 + iou, i, j))
                    continue
            if identity >= identity_threshold:
                edges.append((identity, i, j))

    parents = list(range(len(speakers)))
    windows = [{speaker.window} for speaker in speakers]
    vectors = [[s.embedding] if s.embedding is not None else [] for s in speakers]
    members = [{i} for i in range(len(speakers))]

    def root(node):
        while parents[node] != node:
            node = parents[node]
        return node

    for confidence, i, j in sorted(edges, reverse=True):
        a, b = root(i), root(j)
        if a == b:
            continue
        shared_window = bool(windows[a] & windows[b])
        if shared_window and not merge_nonoverlap:
            continue
        if merge_nonoverlap:
            simultaneous = any(
                max(x.start, y.start) < min(x.end, y.end)
                for left in members[a]
                for right in members[b]
                for x in speakers[left].core_turns
                for y in speakers[right].core_turns
            )
            if simultaneous:
                continue
            if shared_window and (
                not vectors[a]
                or not vectors[b]
                or any(
                    float(x @ y) < same_window_threshold
                    for x in vectors[a]
                    for y in vectors[b]
                )
            ):
                continue
        if confidence < 2 and any(
            float(left @ right) < 0.53 for left in vectors[a] for right in vectors[b]
        ):
            continue
        a, b = sorted((a, b))
        parents[b] = a
        windows[a].update(windows[b])
        vectors[a].extend(vectors[b])
        members[a].update(members[b])

    return sorted(
        (
            Turn(turn.start, turn.end, f"speaker-{root(i) + 1}")
            for i, speaker in enumerate(speakers)
            for turn in speaker.core_turns
        ),
        key=lambda turn: (turn.start, turn.end, turn.speaker),
    )


def check_nonoverlap_linking():
    first = [Turn(0, 1000, "a")]
    second = [Turn(1000, 2000, "b")]
    voice = np.array([1.0, 0.0])
    pieces = [
        LocalSpeaker(0, first, first, voice),
        LocalSpeaker(0, second, second, voice),
    ]
    assert len({t.speaker for t in link_recording(pieces)}) == 2
    assert len({t.speaker for t in link_recording(pieces, merge_nonoverlap=True)}) == 1
    overlap = [Turn(900, 2000, "b")]
    pieces[1] = LocalSpeaker(0, overlap, overlap, voice)
    assert len({t.speaker for t in link_recording(pieces, merge_nonoverlap=True)}) == 2
    pieces[1] = LocalSpeaker(0, second, second, np.array([0.7, np.sqrt(0.51)]))
    assert len({t.speaker for t in link_recording(pieces, merge_nonoverlap=True)}) == 2
    assert (
        len(
            {
                t.speaker
                for t in link_recording(
                    pieces, merge_nonoverlap=True, same_window_threshold=0.60
                )
            }
        )
        == 1
    )
    pieces[1] = LocalSpeaker(2, second, second, np.array([0.62, np.sqrt(1 - 0.62**2)]))
    assert len({t.speaker for t in link_recording(pieces)}) == 2
    assert (
        len({t.speaker for t in link_recording(pieces, identity_threshold=0.60)}) == 1
    )


def chunk_linked_diarization(pcm, extractor, predict, decode, *, core_frames=CORE):
    anchors = {}
    witnesses = {}
    previous = {}
    output = []
    pieces = []
    window_count = 0
    total = (len(pcm) + SAMPLES_PER_FRAME - 1) // SAMPLES_PER_FRAME
    for start in range(0, total, core_frames):
        end = min(total, start + core_frames)
        left, right = max(0, start - CONTEXT), min(total, end + CONTEXT)
        clip = pcm[left * SAMPLES_PER_FRAME : right * SAMPLES_PER_FRAME]
        probabilities, _ = predict(clip)
        window_count += 1
        raw = decode(probabilities)
        local = {}
        for turn in raw:
            t = Turn(
                turn.start + left * FRAME_MS, turn.end + left * FRAME_MS, turn.speaker
            )
            local.setdefault(turn.speaker, []).append(t)
        rivals = (probabilities >= 0.5).sum(axis=1)
        vectors = {
            slot: embedding(
                extractor, clip, (probabilities[:, int(slot)] >= 0.65) & (rivals == 1)
            )
            for slot in local
        }
        matches = match_window(
            local,
            vectors,
            anchors,
            previous,
            left * FRAME_MS,
            (start + CONTEXT) * FRAME_MS,
        )
        previous = {}
        for slot, turns in local.items():
            core = [
                Turn(
                    max(t.start, start * FRAME_MS),
                    min(t.end, end * FRAME_MS),
                    t.speaker,
                )
                for t in turns
                if t.start < end * FRAME_MS and t.end > start * FRAME_MS
            ]
            if core:
                pieces.append(
                    LocalSpeaker(window_count - 1, turns, core, vectors[slot])
                )
            speaker = matches.get(slot)
            if speaker is None:
                if not core or len(anchors) >= MAX_SPEAKERS:
                    continue
                speaker = f"sp-{len(anchors) + 1:02d}"
                anchors[speaker] = None
                witnesses[speaker] = set()
            vector, profile = vectors[slot], anchors[speaker]
            if vector is not None:
                if profile is None:
                    anchors[speaker] = vector
                elif vector @ profile >= 0.55:
                    average = 0.75 * profile + 0.25 * vector
                    anchors[speaker] = average / np.linalg.norm(average)
            previous[speaker] = turns
            witnesses[speaker].add(window_count)
            output.extend(
                Turn(t.start, t.end, speaker) for t in core if t.end > t.start
            )
    return (
        output,
        consolidate_profiles(output, anchors, witnesses),
        pieces,
        window_count,
    )
