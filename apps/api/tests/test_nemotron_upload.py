"""Regression checks for isolated activity output and upload fallback."""

from types import SimpleNamespace

import pytest

from app.services.asr import engines, nemotron_upload
from app.services.asr.diarization import Turn


@pytest.mark.parametrize(
    "data", ["[[-1, 20, 0]]", "[[0, 10, 8]]", "[[0, 11, 2]]", "[[0, true, 2]]"]
)
def test_reject_turns_outside_contract(data):
    with pytest.raises(ValueError):
        nemotron_upload.parse_turns(data, 10)


def test_optional_stage_runs_before_whisper_and_fails_open(monkeypatch):
    order = []
    engine = engines.FasterWhisperEngine()

    def decode(path, language, **kwargs):
        order.append("whisper")
        return kwargs.get("acoustic_turns")

    def activity(*_, **kwargs):
        order.append("activity")
        return [Turn(0, 1000, 1)]

    monkeypatch.setattr(
        engines,
        "get_settings",
        lambda: SimpleNamespace(
            diarization_speech_recovery=False,
            diarization_asr_window_seconds=0,
        ),
    )
    monkeypatch.setattr(engines, "wav_duration_sec", lambda _: 2)
    monkeypatch.setattr(engine, "transcribe", decode)
    monkeypatch.setattr(nemotron_upload, "predict_upload", activity)
    assert engines.transcribe_upload("fixture.wav", "en", engine, nemotron=True) == [
        Turn(0, 1000, 1)
    ]
    assert order == ["activity", "whisper"]

    def fail(*_, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(nemotron_upload, "predict_upload", fail)
    assert engines.transcribe_upload("fixture.wav", "en", engine, nemotron=True) is None
    assert order == ["activity", "whisper", "whisper"]


def test_mixed_processing_preserves_global_time_when_retrying_a_speaker_window(monkeypatch):
    calls = []
    audio = [0] * (16000 * 8)
    turns = [Turn(0, 3900, 0), Turn(4100, 8000, 1)]

    def windows(model, samples, left, right):
        yield left, right, "id" if left == 0 else "en"

    def decode(samples, **options):
        language, beam = options["language"], options["beam_size"]
        calls.append((language, beam))
        word = "Siap" if language == "id" else "Ready"
        score = -1.0 if language == "en" and beam == 2 else -0.2
        return iter(
            [
                SimpleNamespace(
                    text=word,
                    start=0.25,
                    end=1,
                    words=[SimpleNamespace(word=word, start=0.25, end=1)],
                    avg_logprob=score,
                )
            ]
        ), None

    monkeypatch.setattr(engines, "_read_samples", lambda _: audio)
    monkeypatch.setattr(engines, "_mixed_regions", lambda _: [{"start": 0, "end": len(audio)}])
    monkeypatch.setattr(engines, "_mixed_language_windows", windows)
    monkeypatch.setattr(engines, "_get_fw_model", lambda: SimpleNamespace(transcribe=decode))
    result = engines.FasterWhisperEngine().transcribe_mixed_upload(
        "fixture.wav", acoustic_turns=turns
    )
    assert calls == [("id", 2), ("en", 2), ("en", 5)]
    assert [(row.start_ms, row.language, row.speaker) for row in result] == [
        (250, "id", "Speaker 1"),
        (4250, "en", "Speaker 2"),
    ]
