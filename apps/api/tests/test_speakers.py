import uuid
from dataclasses import dataclass
from types import ModuleType, SimpleNamespace

from app.db import SessionLocal
from app.jobs.common import replace_segments_and_chunks
from app.models import Meeting, Summary, User
from app.services.asr import diarization, engines, long_upload
from app.services.asr.base import AsrSegment
from app.services.asr.diarization import Turn
from app.services.llm.extractive import extract_action_items
from app.services.qa import build_context
from app.services.summary import _segment_lines
from tests.conftest import upload_meeting


def test_turns_split_words_preserve_text_and_abstain(monkeypatch):
    turns = [
        Turn(0, 1000, 17),
        Turn(1000, 2000, 2),
        Turn(2000, 3000, 9),
        Turn(3000, 4000, 17),
        Turn(4000, 5000, 17),
        Turn(4000, 5000, 9),
    ]
    monkeypatch.setattr(engines, "_read_samples", lambda _: [])
    monkeypatch.setattr(diarization, "detect", lambda *_: turns)
    words = [
        SimpleNamespace(start=i, end=i + 1, word=w)
        for i, w in enumerate(["Satu.", " Two.", " Tiga.", " Lagi.", " Serentak.", " Jauh."])
    ]
    text = "".join(w.word for w in words)
    decoded = [SimpleNamespace(start=0, end=6, words=words, text=text)]
    original = [AsrSegment(0, 6000, text)]
    result = diarization.label_upload([], original, [(decoded[0], 0)], "models")
    assert [s.speaker for s in result] == ["Speaker 1", "Speaker 2", "Speaker 3", "Speaker 1", None]
    assert [s.start_ms for s in result] == [0, 1000, 2000, 3000, 4000]
    assert " ".join(s.text for s in result) == text
    assert _segment_lines(result)[1] == "[00:01] Speaker 2: Two."

    def unavailable(*args):
        raise RuntimeError

    monkeypatch.setattr(diarization, "detect", unavailable)
    assert diarization.label_upload([], original, [(decoded[0], 0)], "missing") == original


def test_explicit_owner_wins_over_speaker_and_decisions_are_not_assignments():
    items = extract_action_items(
        "Speaker 1: Rina, tolong uji login Jumat.\n"
        "Speaker 2: Saya akan kirim hasil uji.\n"
        "Speaker 3: Kita sepakat akan menutup pendaftaran."
    )
    assert [(a["owner"], a["due"]) for a in items] == [("Rina", "Jumat"), ("Speaker 2", None)]


def test_rename_scoped_to_meeting_updates_tasks_and_context(user_a, user_b):
    browser, _ = user_a
    other, _ = user_b
    mid = uuid.UUID(upload_meeting(browser)[0])
    path = f"/api/v1/meetings/{mid}/speaker"
    body = {"previous": "Speaker 1", "name": "Dina"}
    with SessionLocal() as db, db.begin():
        meeting = db.get(Meeting, mid)
        replace_segments_and_chunks(
            db,
            meeting,
            [
                AsrSegment(0, 1000, "Saya akan kirim laporan Jumat.", "Speaker 1"),
                AsrSegment(1000, 2000, "Baik.", "Speaker 2"),
                AsrSegment(2000, 3000, "Siap.", "Speaker 1"),
            ],
        )
        db.get(Summary, mid).action_items = [{"owner": "Speaker 1", "task": "Kirim", "done": True}]
    assert other.patch(path, json=body).status_code == 404
    assert browser.patch(path, json={**body, "name": "Speaker 2"}).status_code == 409
    assert browser.patch(path, json={**body, "name": "[T1]"}).status_code == 422
    assert browser.patch(path, json=body).json() == {"updated": 2}
    assert browser.patch(path, json=body).status_code == 404
    with SessionLocal() as db:
        meeting = db.get(Meeting, mid)
        (task,) = db.get(Summary, mid).action_items
        assert task == {"owner": "Dina", "task": "Kirim", "done": True}
        blocks, _ = build_context(
            db,
            db.get(User, meeting.user_id),
            meeting,
            "Siapa kirim laporan?",
            False,
            "post",
            account_provider=True,
        )
        block = next(b for b in blocks if b.citation["start_ms"] == 0)
        assert "Dina: Saya" in block.text
        assert block.source == "Saya akan kirim laporan Jumat."


def test_fragment_consolidation_respects_overlap_and_separate_voices():
    class Vector:
        def __init__(self, index):
            self.index = index

        def __matmul__(self, other):
            return 0.9 if other.index != 3 else 0.25

    turns = [
        Turn(0, 10000, 0), Turn(2000, 6000, 1),
        Turn(11000, 14000, 2), Turn(15000, 17000, 3),
    ]
    vectors = {i: Vector(i) for i in range(4)}
    result = diarization._consolidate(turns, vectors)
    assert result == [turns[0], turns[1], Turn(11000, 14000, 0), turns[3]]
    assert diarization._consolidate(turns, {}) == turns


def test_mixed_upload_uses_one_recording_clock_and_keeps_language(monkeypatch):
    calls = []
    pcm = [0] * (16000 * 6)
    engine = engines.FasterWhisperEngine()

    def transcribe(audio, **options):
        assert options["word_timestamps"] is True
        word = " Ya" if options["language"] == "id" else " Yes"
        words = [SimpleNamespace(start=0.25, end=1.5, word=word)]
        return [SimpleNamespace(start=0.25, end=1.5, text=word, words=words)], None

    def detect(samples, directory):
        calls.append(len(samples))
        return [Turn(0, 1900, 7), Turn(2100, 3900, 8), Turn(4100, 6000, 7)]

    monkeypatch.setattr(diarization, "detect", detect)
    monkeypatch.setattr(engines, "_get_fw_model", lambda: SimpleNamespace(transcribe=transcribe))
    monkeypatch.setattr(engines, "_read_samples", lambda _: pcm)
    monkeypatch.setattr(engines, "_mixed_regions", lambda _: [
        {"start": 0, "end": 64000}, {"start": 64000, "end": len(pcm)},
    ])
    def language_windows(_, audio, start, end):
        yield start, end, "id" if start == 0 else "en"

    monkeypatch.setattr(engines, "_mixed_language_windows", language_windows)
    result = engines.transcribe_upload("example.wav", "mixed", engine, speakers="model")
    assert calls == [96000]
    assert [(s.start_ms, s.language, s.speaker, s.text) for s in result] == [
        (250, "id", "Speaker 1", "Ya"),
        (2250, "en", "Speaker 2", "Yes"),
        (4250, "en", "Speaker 1", "Yes"),
    ]


def test_alignment_loss_does_not_drop_words_or_force_a_speaker(monkeypatch):
    monkeypatch.setattr(diarization, "detect",
                        lambda *_: [Turn(0, 1000, 1), Turn(1000, 2000, 2)])
    row = SimpleNamespace(words=[SimpleNamespace(start=0, end=0.5, word="Only")])
    original = [AsrSegment(0, 2000, "Only part of this was aligned.", language="en")]
    assert diarization.label_upload([], original, [(row, 0)], "models") == original


def test_single_unknown_guest_is_not_forced_into_the_nearest_voice():
    class Vector(tuple):
        def __matmul__(self, other):
            return sum(a * b for a, b in zip(self, other, strict=True))

    turns = [Turn(0, 50000, 1), Turn(50000, 90000, 2), Turn(91000, 92800, 3)]
    vectors = {1: Vector([1., 0., 0.]), 2: Vector([0., 1., 0.]),
               3: Vector([0.4, 0., 0.916515])}
    assert diarization._consolidate(turns, vectors) == turns


def test_short_segment_clusters_without_recurrence_are_rejected(monkeypatch):
    import sys

    np = ModuleType("numpy")
    monkeypatch.setitem(sys.modules, "numpy", np)
    original = [Turn(0, 28000, 1), Turn(28100, 46000, 2)]
    # Reject label inflation before even looking at the similarity scores.
    assert not diarization._supported_resegmentation([], [[i] for i in range(9)], None, original)
    windows = [(i * 2000, i * 2000 + 1300) for i in range(5)]
    # One isolated burst would create an extra person.
    assert not diarization._supported_resegmentation(windows, [[4], [0, 1], [2, 3]], None, original)


def test_small_alignment_overlap_keeps_timestamps_and_both_speaker_labels():
    row = SimpleNamespace(words=[
        SimpleNamespace(start=0.0, end=0.52, word="Indo"),
        SimpleNamespace(start=0.48, end=1.0, word=" English"),
    ])
    result = diarization.label_upload(
        [], [AsrSegment(0, 1000, "Indo English", language="id")], [(row, 0)], "",
        turns=[Turn(0, 500, 1), Turn(500, 1000, 2)],
    )
    assert [(s.start_ms, s.end_ms, s.text, s.speaker, s.language) for s in result] == [
        (0, 500, "Indo", "Speaker 1", "id"),
        (500, 1000, "English", "Speaker 2", "id"),
    ]


def test_fully_covered_short_word_is_labeled_without_bridging_silence():
    row = SimpleNamespace(words=[
        SimpleNamespace(start=0.0, end=0.06, word="Ya."),
        SimpleNamespace(start=1.5, end=1.9, word=" Siap."),
    ])
    result = diarization.label_upload(
        [], [AsrSegment(0, 1900, "Ya. Siap.")], [(row, 0)], "",
        turns=[Turn(0, 300, 1), Turn(1400, 2000, 1)],
    )
    assert [(s.start_ms, s.end_ms, s.text, s.speaker) for s in result] == [
        (0, 60, "Ya.", "Speaker 1"),
        (1500, 1900, "Siap.", "Speaker 1"),
    ]


def test_exclusive_intervals_exclude_simultaneous_speakers():
    observed = [
        Turn(0, 1000, 1), Turn(700, 1700, 2), Turn(900, 1100, 1),
        Turn(2000, 2400, 2), Turn(2400, 2600, 2), Turn(3200, 3800, 3),
    ]
    assert diarization._exclusive_turns(observed) == {
        1: [Turn(0, 700, 1)],
        2: [Turn(1100, 1700, 2), Turn(2000, 2600, 2)],
        3: [Turn(3200, 3800, 3)],
    }


def test_untimed_punctuation_preserves_the_two_word_clocks():
    raw = SimpleNamespace(words=[
        SimpleNamespace(start=0, end=0, word='"'),
        SimpleNamespace(start=0, end=0.6, word="Ya"),
        SimpleNamespace(start=0.6, end=0.6, word='."'),
        SimpleNamespace(start=0.6, end=1, word=" Thanks"),
    ])
    segments = [AsrSegment(0, 1000, '"Ya." Thanks', language="id")]
    output = diarization.label_upload(
        [], segments, [(raw, 0)], "", turns=[Turn(0, 600, 4), Turn(600, 1000, 2)],
    )
    assert [(r.start_ms, r.end_ms, r.text, r.speaker, r.language) for r in output] == [
        (0, 600, '"Ya."', "Speaker 1", "id"),
        (600, 1000, "Thanks", "Speaker 2", "id"),
    ]
    raw.words[2].word = " beda"
    segments = [AsrSegment(0, 1000, '"Ya beda Thanks', language="id")]
    assert diarization._aligned_words(segments[0], raw, 0) == []


def test_bounded_asr_windows_preserve_absolute_word_offsets(monkeypatch):
    @dataclass
    class Word:
        start: float
        end: float

    @dataclass
    class Row:
        start: float
        end: float
        words: list[Word]

    monkeypatch.setattr(
        long_upload, "quiet_windows", lambda *_: iter([(0, 16000), (16000, 32000)])
    )
    calls = []

    def transcribe(audio, **kwargs):
        calls.append((len(audio), kwargs["language"]))
        return iter([Row(0.25, 0.75, [Word(0.25, 0.75)])]), "first"

    model = SimpleNamespace(transcribe=transcribe)
    rows, info = long_upload.transcribe_in_windows(model, range(32000), 1, language="id")
    assert calls == [(16000, "id")]
    assert list(rows) == [
        Row(0.25, 0.75, [Word(0.25, 0.75)]),
        Row(1.25, 1.75, [Word(1.25, 1.75)]),
    ]
    assert calls == [(16000, "id"), (16000, "id")]
    assert info == "first"


def test_upload_recovers_only_words_inside_the_gap_and_preserves_original_on_error(monkeypatch):
    settings = SimpleNamespace(diarization_speech_recovery=True, diarization_asr_window_seconds=0)
    monkeypatch.setattr(engines, "get_settings", lambda: settings)
    monkeypatch.setattr(engines, "_read_samples", lambda _: [0.0] * 128000)
    turns = []

    def detect(*_):
        turns.append(True)
        return [Turn(0, 5000, 0)]

    monkeypatch.setattr(diarization, "detect", detect)

    class Decoder:
        fails = False

        def transcribe(self, _, **opts):
            if opts["vad_filter"]:
                return [SimpleNamespace(start=0, end=1, text="Begin.", words=[
                    SimpleNamespace(start=0, end=1, word="Begin.")
                ])], SimpleNamespace(language="en")
            if self.fails:
                raise RuntimeError("retry unavailable")
            return [SimpleNamespace(avg_logprob=-0.3, no_speech_prob=0.1, words=[
                SimpleNamespace(start=0.06, end=0.12, word="Begin."),
                SimpleNamespace(start=0.4, end=0.7, word=" detail."),
            ])], None

    decoder = Decoder()
    monkeypatch.setattr(engines, "_get_fw_model", lambda: decoder)
    engine = engines.FasterWhisperEngine()
    rows = engines.transcribe_upload("meeting.wav", "en", engine, speakers="model")
    assert [(r.start_ms, r.end_ms, r.text, r.speaker) for r in rows] == [
        (0, 1000, "Begin.", "Speaker 1"),
        (1350, 1650, "detail.", "Speaker 1"),
    ]
    assert len(turns) == 1

    decoder.fails = True
    rows = engines.transcribe_upload("meeting.wav", "en", engine, speakers="model")
    assert [r.text for r in rows] == ["Begin."]
    assert len(turns) == 2
