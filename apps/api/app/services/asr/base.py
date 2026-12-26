"""Antarmuka ASR bersama (Bagian 9.3)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class AsrSegment:
    start_ms: int
    end_ms: int
    text: str
    speaker: str | None = None


class AsrError(Exception):
    pass


class AsrEngine(Protocol):
    name: str

    def transcribe(self, wav_path: str, language: str | None) -> list[AsrSegment]: ...


def language_for(meeting_language: str, *, detect_mixed: bool = False) -> str | None:
    """Live dan unggahan tanpa deteksi tetap memakai ID untuk mode mixed."""
    if meeting_language == "mixed" and detect_mixed:
        return "mixed"
    return {"auto": None, "id": "id", "en": "en", "mixed": "id"}.get(meeting_language)
