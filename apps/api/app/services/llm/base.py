"""Antarmuka LlmClient (Bagian 9.7)."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


@dataclass
class LlmResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


class LlmUnavailable(Exception):
    pass


class LlmClient(Protocol):
    name: str

    def complete(
        self,
        messages: list[dict],
        *,
        model: str,
        max_tokens: int,
        temperature: float = 0.2,
    ) -> LlmResult: ...

    def stream(
        self,
        messages: list[dict],
        *,
        model: str,
        max_tokens: int,
        temperature: float = 0.2,
    ) -> Iterator[str]: ...
