from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.asr import nemotron_upload


@pytest.mark.parametrize(
    "language,ms,rotate,recover,expected",
    [
        ("en", 90001, True, True, True),
        ("en", 90000, True, True, False),
        ("en", 95000, False, True, False),
        ("en", 95000, True, False, False),
        ("id", 95000, True, True, False),
        ("mixed", 95000, True, True, False),
        (None, 95000, True, True, False),
    ],
)
def test_distant_recovery_routing(tmp_path, monkeypatch, language, ms, rotate, recover, expected):
    stub = tmp_path / "placeholder"
    stub.touch()
    config = SimpleNamespace(
        diarization_nemotron_python=str(stub),
        diarization_nemotron_model_dir=str(tmp_path),
        diarization_nemotron_rotate_english=rotate,
        diarization_nemotron_recover_english=recover,
    )

    def capture(args, **kwargs):
        assert ("--recover" in args) is expected
        assert not expected or "--rotate" in args
        assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
        Path(args[6]).write_text("[]")

    monkeypatch.setattr(nemotron_upload.subprocess, "run", capture)
    assert nemotron_upload.predict_upload(str(stub), ms, config, language=language) == []
