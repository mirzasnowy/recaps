import pytest

from app.services.asr.base import AsrSegment
from app.services.asr.diarization import SupportedTurns, Turn, attribute
from app.services.asr.nemotron_upload import parse_turns


def test_second_track_preserves_primary_and_refuses_competitors():
    turns = parse_turns(
        '{"primary":[[0,200,4],[800,1000,1]],'
        '"supported":[[0,600,4],[400,1000,1],[0,100,1]]}', 1000,
    )
    assert isinstance(turns, SupportedTurns)
    assert list(turns) == [Turn(0, 200, 4), Turn(800, 1000, 1)]
    words = [AsrSegment(n, n + 200, "test") for n in range(0, 1000, 200)]
    attribute(words, turns)
    assert [w.speaker for w in words] == [
        "Speaker 1", "Speaker 1", None, "Speaker 2", "Speaker 2"
    ]


def test_weak_track_never_introduces_a_voice():
    turns = SupportedTurns([Turn(0, 150, 3)], [Turn(300, 450, 7)])
    words = [AsrSegment(0, 150, "start"), AsrSegment(300, 450, "unknown")]
    attribute(words, turns)
    assert [w.speaker for w in words] == ["Speaker 1", None]
    with pytest.raises(ValueError):
        parse_turns('{"primary":[],"supported":[[0,100,8]]}', 100)
