"""Bound STFT workspace while retaining Whisper's complete input timeline."""

import numpy as np
from app.services.asr.whisper_features import blocked_features


def verify_features(extractor_type):
    rng = np.random.default_rng(533)
    cases = [
        (np.zeros(2551, dtype=np.float32), 160, None),
        (rng.normal(0, 0.15, 32781).astype(np.float32), 0, None),
        (rng.normal(0, 0.15, 92641).astype(np.float32), 160, 9),
    ]
    errors = []
    for audio, padding, chunk in cases:
        standard = extractor_type()
        bounded = extractor_type()
        expected = standard(audio, padding=padding, chunk_length=chunk)
        actual = blocked_features(bounded, audio, padding, chunk, block_frames=17)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=2e-6)
        if (
            actual.dtype != expected.dtype
            or bounded.nb_max_frames != standard.nb_max_frames
        ):
            raise ValueError("Feature extraction changed the encoder input format")
        errors.append(float(np.max(np.abs(actual - expected))))
    return max(errors)
