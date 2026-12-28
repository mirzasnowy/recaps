"""Tabel harga dari prices.yaml (Bagian 9.7): harga tidak ditulis keras di kode."""

from functools import lru_cache
from pathlib import Path

import yaml

from app.config import get_settings
from app.services.llm.account import is_account_model

_DEFAULTS = {
    "llm": {"default": {"input_per_million": 0.15, "output_per_million": 0.60}},
    "asr": {"per_minute": 0},
    "embed": {"per_million_tokens": 0},
}


@lru_cache
def load_prices() -> dict:
    path = Path(get_settings().prices_path)
    if not path.is_file():
        # Cari di root apps/api relatif terhadap file ini.
        path = Path(__file__).resolve().parents[2] / "prices.yaml"
    if path.is_file():
        data = yaml.safe_load(path.read_text()) or {}
        merged = dict(_DEFAULTS)
        merged.update(data)
        return merged
    return _DEFAULTS


def llm_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    if is_account_model(model):
        # Provider invoices are attached to the account owner's provider account.
        return 0.0
    table = load_prices().get("llm", {})
    price = table.get(model) or table.get("default") or {}
    return (
        input_tokens / 1_000_000 * float(price.get("input_per_million", 0))
        + output_tokens / 1_000_000 * float(price.get("output_per_million", 0))
    )


def asr_cost_usd(duration_sec: float) -> float:
    per_minute = float(load_prices().get("asr", {}).get("per_minute", 0))
    return duration_sec / 60.0 * per_minute


def embed_cost_usd(tokens: int) -> float:
    per_million = float(load_prices().get("embed", {}).get("per_million_tokens", 0))
    return tokens / 1_000_000 * per_million
