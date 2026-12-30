"""Try a second supported language when the first decode has weak evidence."""

import re
from copy import copy

MARKERS = {
    "id": frozenset(
        [
            "adalah",
            "akan",
            "atau",
            "belum",
            "bisa",
            "dalam",
            "dan",
            "dari",
            "dengan",
            "ini",
            "itu",
            "juga",
            "kami",
            "karena",
            "kita",
            "pada",
            "saja",
            "saat",
            "saya",
            "sebagai",
            "sudah",
            "supaya",
            "tidak",
            "untuk",
            "yang",
        ]
    ),
    "en": frozenset(
        [
            "and",
            "are",
            "but",
            "can",
            "could",
            "for",
            "from",
            "have",
            "our",
            "should",
            "that",
            "the",
            "their",
            "there",
            "they",
            "this",
            "was",
            "were",
            "which",
            "who",
            "will",
            "with",
            "would",
            "you",
            "your",
        ]
    ),
}


def evidence(rows, language):
    words = re.findall(r"[a-z]+", " ".join(row.text for row in rows).casefold())
    counts = sum(word in MARKERS[language] for word in words)
    opposite = "id" if language == "en" else "en"
    conflicts = sum(word in MARKERS[opposite] for word in words)
    distinct = len(set(words) & MARKERS[language])
    confidence = sum(row.avg_logprob for row in rows) / max(len(rows), 1)
    return distinct, confidence, (counts - conflicts) / max(len(words), 1)


def reuse_mixed_encoder(model):
    import numpy as np

    # Restrict the cache to one upload and one exact feature array. The model
    # can be shared by other callers, so only change the upload's shallow copy.
    worker = copy(model)
    saved_features = None
    saved_encoding = None
    encode = model.encode

    def reuse(features):
        nonlocal saved_features, saved_encoding
        if saved_features is None or not np.array_equal(saved_features, features):
            saved_encoding = encode(features)
            saved_features = features.copy()
        return saved_encoding

    worker.encode = reuse
    return worker


def decode_mixed_window(worker, audio, language, options):
    def transcribe(candidate, beam):
        # Two languages and one recovery beam are sufficient candidates. Each
        # call uses deterministic decoding instead of its own temperature ladder.
        source, _ = worker.transcribe(
            audio, language=candidate, beam_size=beam, temperature=0.0, **options
        )
        return list(source)

    rows = transcribe(language, 1)
    markers, confidence, ratio = evidence(rows, language)
    if rows and markers >= 2 and ratio > 0 and confidence >= -0.55:
        return rows, language
    alternative = "id" if language == "en" else "en"
    other = transcribe(alternative, 1)
    other_markers, other_confidence, other_ratio = evidence(other, alternative)
    if (
        other
        and other_markers >= 2
        and other_ratio > 0
        and (
            not rows
            or (
                other_confidence >= confidence - 0.12
                and other_confidence + other_ratio > confidence + ratio + 0.06
            )
        )
    ):
        return other, alternative
    if not rows or confidence < -0.9:
        rows = transcribe(language, 5)
    return rows, language
