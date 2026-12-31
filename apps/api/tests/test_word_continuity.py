from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.services.asr.base import AsrSegment
from app.services.asr.diarization import Turn, label_upload


def render(monkeypatch, turns, *, enabled=True, lines=None):
    monkeypatch.setattr(get_settings(), "diarization_word_continuity", enabled)
    segments, aligned = [], []
    clock = 0
    for line in lines or [("Hari", " ini", " kita", " mulai")]:
        words = []
        begin = clock
        for text in line:
            words.append(SimpleNamespace(word=text, start=clock / 1000, end=(clock + 250) / 1000))
            clock += 250
        segments.append(AsrSegment(begin, clock, "".join(line).strip(), language="id"))
        aligned.append((SimpleNamespace(words=words), 0))
    return label_upload([], segments, aligned, "", turns=turns)


def test_overlap_continuity_preserves_text_and_time(monkeypatch):
    turns = [Turn(0, 1000, 9), Turn(250, 750, 2)]
    raw = render(monkeypatch, turns, enabled=False)
    assert [s.speaker for s in raw] == ["Speaker 1", None, "Speaker 1"]
    result = render(monkeypatch, turns)
    assert result == [AsrSegment(0, 1000, "Hari ini kita mulai", "Speaker 1", "id")]


@pytest.mark.parametrize(
    "turns",
    [
        [Turn(0, 250, 9), Turn(750, 1000, 9)],
        [Turn(0, 750, 9), Turn(250, 1000, 2)],
        [Turn(0, 1000, 9), Turn(250, 750, 2), Turn(250, 750, 3)],
        [Turn(0, 500, 9), Turn(250, 750, 2), Turn(500, 1000, 9)],
    ],
)
def test_ambiguous_boundaries_remain_unknown(monkeypatch, turns):
    assert render(monkeypatch, turns) == render(monkeypatch, turns, enabled=False)


def test_no_bridge_between_sentences_or_rows(monkeypatch):
    turns = [Turn(0, 1000, 9), Turn(250, 750, 2)]
    for lines in [[("Ya.", " Ini", " hari", " ini")], [("Ya", " ini"), ("hari", " ini")]]:
        assert any(w.speaker is None for w in render(monkeypatch, turns, lines=lines))
