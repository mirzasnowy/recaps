"""Experimental linking of short local diarization windows inside one recording."""

import numpy as np
from scipy.optimize import linear_sum_assignment
from speaker_scores import Turn

FRAME_MS = 80
SAMPLES_PER_FRAME = 1280
CORE = 250
CONTEXT = 25
MAX_SPEAKERS = 12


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


def chunk_linked_diarization(pcm, extractor, predict, decode):
    anchors = {}
    witnesses = {}
    previous = {}
    output = []
    window_count = 0
    total = (len(pcm) + SAMPLES_PER_FRAME - 1) // SAMPLES_PER_FRAME
    for start in range(0, total, CORE):
        end = min(total, start + CORE)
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
    return output, consolidate_profiles(output, anchors, witnesses), window_count
