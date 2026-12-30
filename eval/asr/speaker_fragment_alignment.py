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
