import subprocess

import pytest

from app.jobs.process_meeting import (
    UnsupportedAudio,
    inspect_audio,
    probe_duration,
    to_wav_16k_mono,
)
from app.services import storage
from tests.conftest import make_wav_bytes


def test_decoder_caps_duration_for_recorded_webm(tmp_path):
    audio = tmp_path / "input.wav"
    audio.write_bytes(make_wav_bytes(4))
    webm = tmp_path / "input.webm"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(audio), "-c:a", "libopus", str(webm)],
        check=True,
        timeout=15,
    )
    assert inspect_audio(str(webm)) == pytest.approx(4, abs=0.1)
    wav = to_wav_16k_mono(str(webm), str(tmp_path), max_seconds=1)
    assert probe_duration(wav) == pytest.approx(2, abs=0.1)


def test_probe_rejects_non_audio(tmp_path):
    source = tmp_path / "invalid.wav"
    source.write_bytes(b"not audio")
    with pytest.raises(UnsupportedAudio):
        inspect_audio(str(source))


def test_download_never_writes_past_limit(tmp_path):
    storage.put_bytes("test/limit.wav", make_wav_bytes(1))
    target = tmp_path / "download"
    with pytest.raises(ValueError, match="download limit"):
        storage.download_to("test/limit.wav", str(target), limit=16)
    assert target.stat().st_size <= 16
