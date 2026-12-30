"""Bound the Whisper feature buffer on approved long-upload experiments."""

from dataclasses import replace


def quiet_windows(audio, seconds):
    import numpy as np

    maximum = seconds * 16000
    start = 0
    while start + maximum < len(audio):
        target = start + maximum
        tail = audio[target - 24000 : target].reshape(-1, 1600)
        candidate = int(np.argmin(np.mean(np.square(tail), axis=1)))
        # Keep every sample. Boundaries can move by at most 1.45 seconds.
        end = target - 24000 + candidate * 1600 + 800
        yield start, end
        start = end
    if start < len(audio):
        yield start, len(audio)


def transcribe_in_windows(model, audio, seconds, **kwargs):
    if len(audio) <= seconds * 16000:
        return model.transcribe(audio, **kwargs)

    windows = iter(quiet_windows(audio, seconds))
    first, last = next(windows)
    rows, info = model.transcribe(audio[first:last], **kwargs)

    def decode():
        yield from rows
        for start, end in windows:
            stream, _ = model.transcribe(audio[start:end], **kwargs)
            offset = start / 16000
            for segment in stream:
                words = (
                    None
                    if segment.words is None
                    else [
                        replace(word, start=word.start + offset, end=word.end + offset)
                        for word in segment.words
                    ]
                )
                yield replace(
                    segment,
                    start=segment.start + offset,
                    end=segment.end + offset,
                    words=words,
                )

    return decode(), info
