"""Align short-window fragments to stable full-recording speaker tracks."""

import numpy as np
from speaker_chunk_link import embedding
from speaker_scores import Turn


def turn_mask(turns, frames):
    labels = sorted({turn.speaker for turn in turns})
    indexes = {label: index for index, label in enumerate(labels)}
    clock = 80 * np.arange(frames) + 40
    active = np.zeros((frames, len(labels)), dtype=bool)
    for turn in turns:
        active[:, indexes[turn.speaker]] |= (clock >= turn.start) & (clock < turn.end)
    return labels, active


def align_fragments(pcm, extractor, whole, fragmented, frames):
    """Keep the short-window speech timeline and test two fragment merge policies."""
    anchor_labels, anchor_masks = turn_mask(whole, frames)
    fragment_labels, fragment_masks = turn_mask(fragmented, frames)
    if not anchor_labels or not fragment_labels:
        return fragmented, fragmented

    intersections = fragment_masks.astype(np.int32).T @ anchor_masks.astype(np.int32)
    groups = {}
    for index, fragment in enumerate(fragment_labels):
        ranked = sorted(
            range(len(anchor_labels)),
            key=lambda j: intersections[index, j],
            reverse=True,
        )
        nearest = ranked[0]
        support = intersections[index, nearest]
        duration = int(fragment_masks[:, index].sum())
        overlap_with_second = intersections[index, ranked[1]] if len(ranked) > 1 else 0
        if (
            support >= 10
            and support >= 0.68 * duration
            and support - overlap_with_second >= 0.30 * duration
        ):
            groups.setdefault(nearest, []).append((int(support), index, fragment))

    simultaneous = fragment_masks.astype(np.int32).T @ fragment_masks.astype(np.int32)
    exclusive = fragment_masks.sum(axis=1) == 1
    voices = {}
    for group in groups.values():
        if len(group) > 1:
            for _, index, _ in group:
                voices[index] = embedding(
                    extractor, pcm, exclusive & fragment_masks[:, index]
                )

    def combine(use_embeddings):
        replacement = {}
        for group in groups.values():
            shared_identity = []
            for _, index, label in sorted(group, reverse=True):
                for members in shared_identity:
                    if any(simultaneous[index, old] for old, _ in members):
                        continue
                    if use_embeddings:
                        vector = voices.get(index)
                        profiles = [voices.get(old) for old, _ in members]
                        if vector is None or any(
                            profile is None or float(vector @ profile) < 0.52
                            for profile in profiles
                        ):
                            continue
                    replacement[label] = members[0][1]
                    members.append((index, label))
                    break
                else:
                    shared_identity.append([(index, label)])
        return [
            Turn(turn.start, turn.end, replacement.get(turn.speaker, turn.speaker))
            for turn in fragmented
        ]

    return combine(False), combine(True)


def activity_runs(active):
    edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
    return list(zip(edges[::2], edges[1::2], strict=True))


def recover_novel_speakers(pcm, extractor, whole, fragmented, frames):
    """Retain established tracks and test repeatable acoustic evidence for another voice."""
    anchors, anchor_masks = turn_mask(whole, frames)
    _, fragments = turn_mask(fragmented, frames)
    if not 2 <= len(anchors) <= 5 or not fragments.shape[1]:
        return whole

    solo = anchor_masks.sum(axis=1)
    profiles = [
        embedding(extractor, pcm, (solo == 1) & mask) for mask in anchor_masks.T
    ]
    if any(profile is None for profile in profiles):
        return whole
    exclusive = fragments.sum(axis=1) == 1
    candidates = []
    for mask in fragments.T:
        voice_frames = mask & exclusive
        # Take separate enrollment clips. A single unusual syllable cannot
        # supply both pieces of evidence for a new speaker.
        runs = [(a, b) for a, b in activity_runs(voice_frames) if b - a >= 13]
        if len(runs) < 2:
            continue
        longest = sorted(runs, key=lambda span: span[1] - span[0], reverse=True)[:4]
        voices = []
        for start, end in longest:
            region = np.zeros(frames, dtype=bool)
            region[start : min(end, start + 45)] = True
            vector = embedding(extractor, pcm, region)
            if vector is not None:
                voices.append((start, end, vector))
        support = []
        for i, (_, _, primary) in enumerate(voices):
            if max(float(primary @ profile) for profile in profiles) >= 0.45:
                continue
            for _, _, secondary in voices[:i]:
                agreement = float(primary @ secondary)
                if (
                    agreement >= 0.68
                    and max(float(secondary @ profile) for profile in profiles) < 0.45
                ):
                    center = primary + secondary
                    support.append((agreement, center / np.linalg.norm(center)))
        if support:
            confidence, prototype = max(support, key=lambda item: item[0])
            confirmed = np.zeros(frames, dtype=bool)
            for start, end, vector in voices:
                if (
                    float(vector @ prototype) >= 0.68
                    and max(float(vector @ profile) for profile in profiles) < 0.45
                ):
                    confirmed[start:end] = True
            candidates.append((confidence, confirmed, prototype))

    chosen = []
    for _, voice, prototype in sorted(
        candidates, key=lambda item: item[0], reverse=True
    ):
        if len(anchors) + len(chosen) == 6:
            break
        if any(float(earlier @ prototype) >= 0.65 for _, earlier in chosen):
            continue
        chosen.append((voice, prototype))

    if not chosen:
        return whole
    extra = np.column_stack([voice & (solo <= 1) for voice, _ in chosen])
    active_other = extra.any(axis=1)
    updated = np.column_stack((anchor_masks & ~active_other[:, None], extra))
    labels = [*anchors, *(f"new-{i + 1}" for i in range(len(chosen)))]
    return sorted(
        (
            Turn(int(left) * 80, min(len(pcm) // 16, int(right) * 80), label)
            for label, mask in zip(labels, updated.T, strict=True)
            for left, right in activity_runs(mask)
            if int(left) * 80 < len(pcm) // 16
        ),
        key=lambda t: (t.start, t.end, t.speaker),
    )
