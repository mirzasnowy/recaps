"""Test speaker reassignment on clean turns while preserving neural boundaries."""

from collections import defaultdict
from dataclasses import replace

import numpy as np


def unit(vector):
    norm = np.linalg.norm(vector)
    return vector / norm if np.isfinite(norm) and norm > 0 else None


def clean_embeddings(samples, turns, directory):
    import sherpa_onnx
    from app.services.asr.diarization import _voice

    extractor = sherpa_onnx.SpeakerEmbeddingExtractor(
        sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=str(directory / "embedding.onnx"), num_threads=1
        )
    )
    groups = defaultdict(list)
    for i, turn in enumerate(turns):
        span = turn.end - turn.start
        if span >= 1500 and all(
            other.speaker == turn.speaker
            or other.start >= turn.end
            or other.end <= turn.start
            for other in turns
        ):
            groups[turn.speaker].append(i)
    vectors = {}
    for indexes in groups.values():
        longest = sorted(indexes, key=lambda i: turns[i].start - turns[i].end)[:10]
        for index in longest:
            turn = turns[index]
            left = max(turn.start, (turn.start + turn.end - 4800) // 2)
            pcm = samples[left * 16 : min(left + 4800, turn.end) * 16]
            vector = _voice(extractor, pcm)
            if vector is not None:
                vectors[index] = vector
    return vectors


def reassign(turns, vectors, margin):
    by_label = defaultdict(list)
    for index in vectors:
        by_label[turns[index].speaker].append(index)

    def prototype(indexes):
        if len(indexes) < 2:
            return None
        points = np.stack([vectors[i] for i in indexes])
        center = unit(points.mean(axis=0))
        if center is None:
            return None
        # Require most enrollment turns to agree with the cluster center.
        return center if np.median(points @ center) >= 0.67 else None

    centers = {label: prototype(indexes) for label, indexes in by_label.items()}
    swaps = defaultdict(list)
    for i, vector in vectors.items():
        source = turns[i].speaker
        own = prototype([j for j in by_label[source] if i != j])
        if own is None:
            continue
        options = sorted(
            (
                (float(vector @ center), target)
                for target, center in centers.items()
                if target != source and center is not None
            ),
            reverse=True,
        )
        if not options:
            continue
        score, winner = options[0]
        runner_up = options[1][0] if len(options) > 1 else 0.0
        if score >= 0.70 and score - max(float(vector @ own), runner_up) >= margin:
            swaps[source].append((score, i, winner))

    result = list(turns)
    for source, choices in swaps.items():
        # Preserve two observed source turns as anchors for the existing identity.
        keep = len(by_label[source]) - 2
        for _, i, label in sorted(choices, reverse=True)[:keep]:
            result[i] = replace(result[i], speaker=label)
    return result
