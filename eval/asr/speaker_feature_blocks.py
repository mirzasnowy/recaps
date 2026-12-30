"""Bound STFT workspace while retaining Whisper's complete input timeline."""

import numpy as np


def blocked_features(
    extractor, waveform, padding=160, chunk_length=None, *, block_frames=4096
):
    if chunk_length is not None:
        extractor.n_samples = chunk_length * extractor.sampling_rate
        extractor.nb_max_frames = extractor.n_samples // extractor.hop_length
    width, hop = extractor.n_fft, extractor.hop_length
    audio = waveform.astype(np.float32, copy=False)
    if padding:
        audio = np.pad(audio, (0, padding))
    audio = np.pad(audio, width // 2, mode="reflect")
    frames = (audio.size - width) // hop
    window = np.hanning(width + 1)[:-1].astype(np.float32)
    filters = extractor.mel_filters
    log_mel = np.empty((filters.shape[0], frames), dtype=np.float32)
    for start in range(0, frames, block_frames):
        stop = min(start + block_frames, frames)
        samples = audio[start * hop : (stop - 1) * hop + width]
        spectrum = extractor.stft(
            samples, width, hop, window=window, center=False, return_complex=True
        ).astype(np.complex64, copy=False)
        power = np.square(np.abs(spectrum))
        mel = filters @ power
        np.clip(mel, 1e-10, None, out=mel)
        np.log10(mel, out=log_mel[:, start:stop])
    np.maximum(log_mel, log_mel.max() - 8, out=log_mel)
    log_mel += 4
    log_mel /= 4
    return log_mel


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
