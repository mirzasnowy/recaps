from types import SimpleNamespace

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
