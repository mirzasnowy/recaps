"""Bound Faster Whisper's FFT workspace without splitting the decoder timeline."""

import numpy as np


def blocked_features(extractor, waveform, padding=160, chunk_length=None, *, block_frames=4096):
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
    # Match the frequency-by-time layout of the upstream transposed STFT.
    # The full mel product uses that layout and the original matrix dimensions.
    power = np.empty((width // 2 + 1, frames), dtype=np.float32, order="F")
    for start in range(0, frames, block_frames):
        stop = min(start + block_frames, frames)
        samples = audio[start * hop : (stop - 1) * hop + width]
        spectrum = extractor.stft(
            samples, width, hop, window=window, center=False, return_complex=True
        ).astype(np.complex64, copy=False)
        power[:, start:stop] = np.abs(spectrum) ** 2
    mel = extractor.mel_filters @ power
    del power
    np.clip(mel, 1e-10, None, out=mel)
    log_mel = np.log10(mel, out=mel)
    # The dynamic-range floor uses the peak of the whole recording.
    np.maximum(log_mel, log_mel.max() - 8, out=log_mel)
    log_mel += 4
    log_mel /= 4
    return log_mel


class BlockedWhisperFeatures:
    def __init__(self, original):
        self.original = original

    def __getattr__(self, name):
        return getattr(self.original, name)

    def __call__(self, waveform, padding=160, chunk_length=None):
        if waveform.ndim != 1 or waveform.size < 60 * self.sampling_rate:
            return self.original(waveform, padding=padding, chunk_length=chunk_length)
        return blocked_features(self.original, waveform, padding, chunk_length)
