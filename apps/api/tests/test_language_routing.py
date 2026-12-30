from types import SimpleNamespace

import pytest

from app.services import summary
from app.services.asr import engines
from app.services.asr.base import AsrSegment, language_for


def test_mixed_audio_uses_window_language_detection(monkeypatch):
    calls = []

    def transcribe(samples, **options):
        calls.append(options)
        return [SimpleNamespace(start=0, end=2, text="Bahasa campuran")], None

    monkeypatch.setattr(engines, "_read_samples", lambda path: [])
    monkeypatch.setattr(engines, "_get_fw_model", lambda: SimpleNamespace(transcribe=transcribe))
    engine = engines.FasterWhisperEngine()
    engine.transcribe("fixture.wav", language_for("mixed"))
    engine.transcribe("fixture.wav", language_for("id"))
    assert calls[0]["multilingual"] and calls[0]["language"] is None
    assert not calls[0]["condition_on_previous_text"]
    assert not calls[1]["multilingual"] and calls[1]["language"] == "id"



def test_short_bilingual_upload_uses_language_boundaries_and_original_timestamps(monkeypatch):
    engine = engines.FasterWhisperEngine()
    empty = [0] * 16000
    first, second = empty * 2, [1] * len(empty) * 2
    audio = first + empty + second
    calls = []

    def transcribe(samples, **options):
        calls.append(options["language"])
        return [SimpleNamespace(start=0.25, end=1.75, text=options["language"])], None

    def detect_language(*, audio):
        language = "en" if audio[0] == 0 else "id"
        return language, 0.7, [(language, 0.7)]

    monkeypatch.setattr(engines, "_get_fw_model",
                        lambda: SimpleNamespace(transcribe=transcribe, detect_language=detect_language))
    monkeypatch.setattr(engines, "_read_samples", lambda _path: audio)
    monkeypatch.setattr(engines, "_mixed_regions", lambda _audio: [
        {"start": 0, "end": 32000}, {"start": 48000, "end": 80000},
    ])
    rows = engines.transcribe_upload("fixture.wav", "mixed", engine)
    assert calls == ["en", "id"]
    assert rows == [
        AsrSegment(250, 1750, "en", language="en"),
        AsrSegment(3250, 4750, "id", language="id"),
    ]


def test_window_grouping_keeps_language_switches_and_large_gaps():
    windows = [
        (0, 32000, "id"), (35000, 58000, "id"), (60000, 95000, "en"),
        (96000, 160000, "en"), (166000, 180000, "en"),
    ]
    assert list(engines._group_language_windows(iter(windows))) == [
        (0, 58000, "id"), (60000, 160000, "en"), (166000, 180000, "en"),
    ]


def test_short_pause_can_separate_languages_inside_one_vad_region():
    np = pytest.importorskip("numpy")

    audio = np.concatenate([np.full(64000, 0.2), np.zeros(1600), np.full(64000, -0.2)])

    def detect_language(*, audio):
        code = "id" if audio.mean() > 0 else "en"
        return code, 0.95, [(code, 0.95)]

    model = SimpleNamespace(detect_language=detect_language)
    assert list(engines._mixed_language_windows(model, audio, 0, len(audio))) == [
        (0, 64800, "id"), (64800, len(audio), "en"),
    ]

def test_summary_receives_meeting_language_and_preserves_distinct_owners(monkeypatch):
    calls = []
    fixture = (
        '{"summary_md":"Ringkasan rapat.", "action_items":['
        '{"task":"Kirim laporan", "owner":"Rina", "due":"Senin"},'
        '{"task":"Kirim laporan", "owner":"Dewi", "due":"Selasa"}]}'
    )

    def complete(text, _provider):
        calls.append(text)
        return fixture, 0, 0, "fixture"

    monkeypatch.setattr(summary, "_call_llm", complete)
    monkeypatch.setattr(summary, "SINGLE_CALL_TOKEN_BUDGET", 10)
    result = summary.summarize_segments([
        AsrSegment(0, 2000, "Rina, kirim laporan hari Senin."),
        AsrSegment(2000, 4000, "Dewi, kirim laporan hari Selasa."),
    ], language="mixed")
    assert len(calls) == 2
    assert all(call.startswith("Bahasa keluaran: Bahasa Indonesia.") for call in calls)
    assert [item.owner for item in result.action_items] == ["Rina", "Dewi"]
