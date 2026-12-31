"""Bound the optional diarization subprocess and validate its result."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from app.services.asr.diarization import SupportedTurns, Turn

MAX_RESULT_BYTES = 2 * 1024 * 1024


def _parse_rows(rows, duration_ms: int) -> list[Turn]:
    if not isinstance(rows, list):
        raise ValueError("Invalid activity output")
    turns = []
    for row in rows:
        if not isinstance(row, list) or len(row) != 3 or any(type(n) is not int for n in row):
            raise ValueError("Invalid turn")
        start, end, label = row
        if not 0 <= start < end <= duration_ms or not 0 <= label < 8:
            raise ValueError("Turn outside the recording or speaker slots")
        turns.append(Turn(start, end, label))
    return sorted(turns, key=lambda turn: (turn.start, turn.end, turn.speaker))


def parse_turns(data: str, duration_ms: int) -> list[Turn]:
    rows = json.loads(data)
    if isinstance(rows, dict) and set(rows) == {"primary", "supported"}:
        return SupportedTurns(
            _parse_rows(rows["primary"], duration_ms),
            _parse_rows(rows["supported"], duration_ms),
        )
    return _parse_rows(rows, duration_ms)


def predict_upload(path: str, duration_ms: int, settings, *, language: str | None) -> list[Turn]:
    python = Path(settings.diarization_nemotron_python)
    model = Path(settings.diarization_nemotron_model_dir)
    if (
        not python.is_absolute()
        or not python.is_file()
        or not model.is_absolute()
        or not model.is_dir()
    ):
        raise ValueError("Nemotron runtime or model unavailable")
    if not 2000 <= duration_ms <= 1_800_000:
        raise ValueError("Recording outside the supported duration")
    with tempfile.TemporaryDirectory(prefix="recaps-speaker-") as tmp:
        result = Path(tmp) / "turns.json"
        args = [
            str(python),
            "-I",
            "-B",
            str(Path(__file__).with_name("nemotron_cpu.py")),
            str(Path(path).resolve(strict=True)),
            str(model),
            str(result),
        ]
        rotate = settings.diarization_nemotron_rotate_english
        if rotate and language == "en" and duration_ms > 90000:
            args.append("--rotate")
            if settings.diarization_nemotron_recover_english:
                args.append("--recover")
        # The acoustic process only needs a local model and local WAV.
        env = {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "TOKENIZERS_PARALLELISM": "false",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "HOME": tmp,
            "HF_HOME": tmp,
            "TMPDIR": tmp,
            "TORCHINDUCTOR_CACHE_DIR": tmp,
            "USER": "recaps",
        }
        if os.name == "nt":
            env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
            env["TEMP"] = tmp
        subprocess.run(
            args,
            cwd=tmp,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=min(900, 45 + duration_ms // 2000),
        )
        with result.open("rb") as output:
            content = output.read(MAX_RESULT_BYTES + 1)
        if len(content) > MAX_RESULT_BYTES:
            raise ValueError("Activity output exceeds limit")
        return parse_turns(content.decode("utf8"), duration_ms)
