"""Antarmuka ASR bersama (Bagian 9.3)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class AsrSegment:
    start_ms: int
    end_ms: int
    text: str
    speaker: str | None = None
    language: str | None = None


class AsrError(Exception):
    pass


class AsrEngine(Protocol):
    name: str

    def transcribe(self, wav_path: str, language: str | None) -> list[AsrSegment]: ...


def language_for(meeting_language: str) -> str | None:
    """Preserve mixed mode for adapters that can re-detect language by window."""
    return {"auto": None, "id": "id", "en": "en", "mixed": "mixed"}.get(meeting_language)
