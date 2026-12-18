"""Ringkasan + action items (Bagian 9.8): map-reduce, JSON Pydantic,
retry parse 1x, fallback teks mentah + metrik. Transkrip <50 kata tanpa LLM.
"""

import json
import re

from pydantic import BaseModel, ValidationError

from app.observability import (
    get_logger,
    llm_cost_usd_total,
    llm_tokens_total,
    summary_parse_failures_total,
)
from app.services import prices
from app.services.llm import get_llm_client, llm_model_name
from app.services.prompts import SUMMARY_PROMPT_VERSION, SUMMARY_SYSTEM_PROMPT

log = get_logger("recaps.summary")

SHORT_TRANSCRIPT_WORDS = 50
SINGLE_CALL_TOKEN_BUDGET = 8000
MAP_TOKEN_BUDGET = 6000


class ActionItem(BaseModel):
    task: str
    owner: str | None = None
    due: str | None = None
    ref_start_ms: int | None = None


class SummaryOut(BaseModel):
    summary_md: str
    action_items: list[ActionItem] = []


class SummaryResult(BaseModel):
    summary_md: str
    action_items: list[ActionItem] = []
    model: str
    prompt_version: str = SUMMARY_PROMPT_VERSION
    input_tokens: int = 0
    output_tokens: int = 0


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 3)


def parse_summary_json(raw: str) -> SummaryOut:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return SummaryOut.model_validate_json(text)


def _call_llm(user_content: str) -> tuple[str, int, int, str]:
    client = get_llm_client()
    model = llm_model_name("summary")
    messages = [
        {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    result = client.complete(messages, model=model, max_tokens=2000, temperature=0.2)
    if result.input_tokens or result.output_tokens:
        llm_tokens_total.labels(direction="in", model=result.model or model).inc(
            result.input_tokens
        )
        llm_tokens_total.labels(direction="out", model=result.model or model).inc(
            result.output_tokens
        )
        llm_cost_usd_total.labels(model=result.model or model).inc(
            prices.llm_cost_usd(
                result.model or model, result.input_tokens, result.output_tokens
            )
        )
    return result.text, result.input_tokens, result.output_tokens, result.model or model


def _summarize_chunk(text: str) -> tuple[SummaryOut, int, int, str]:
    raw, in_tok, out_tok, model = _call_llm(f"TRANSKRIP:\n{text}")
    try:
        return parse_summary_json(raw), in_tok, out_tok, model
    except (ValidationError, json.JSONDecodeError, ValueError) as first_error:
        # Ulangi satu kali dengan pesan galatnya.
        raw2, in2, out2, model2 = _call_llm(
            f"TRANSKRIP:\n{text}\n\nKeluaran sebelumnya tidak valid: {first_error}. "
            "Keluarkan hanya JSON sesuai skema."
        )
        try:
            return parse_summary_json(raw2), in_tok + in2, out_tok + out2, model2
        except (ValidationError, json.JSONDecodeError, ValueError):
            summary_parse_failures_total.inc()
            log.warning("summary_parse_failure")
            return (
                SummaryOut(summary_md=raw2.strip(), action_items=[]),
                in_tok + in2,
                out_tok + out2,
                model2,
            )


def _segment_lines(segments) -> list[str]:
    lines = []
    for seg in segments:
        minutes, seconds = divmod(seg.start_ms // 1000, 60)
        lines.append(f"[{minutes:02d}:{seconds:02d}] {seg.text}")
    return lines


def summarize_segments(segments) -> SummaryResult:
    full_text = " ".join(seg.text for seg in segments)
    if len(full_text.split()) < SHORT_TRANSCRIPT_WORDS:
        return SummaryResult(
            summary_md="Rapat terlalu singkat untuk diringkas.",
            action_items=[],
            model="none",
        )
    lines = _segment_lines(segments)
    total_tokens = estimate_tokens("\n".join(lines))
    if total_tokens <= SINGLE_CALL_TOKEN_BUDGET:
        out, in_tok, out_tok, model = _summarize_chunk("\n".join(lines))
        return SummaryResult(
            summary_md=out.summary_md,
            action_items=out.action_items,
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
        )
    # Map-reduce: bagi per batas segmen ~6000 token.
    parts: list[list[str]] = []
    current: list[str] = []
    current_tokens = 0
    for line in lines:
        line_tokens = estimate_tokens(line)
        if current and current_tokens + line_tokens > MAP_TOKEN_BUDGET:
            parts.append(current)
            current, current_tokens = [], 0
        current.append(line)
        current_tokens += line_tokens
    if current:
        parts.append(current)

    partials: list[SummaryOut] = []
    total_in = total_out = 0
    model = llm_model_name("summary")
    for part in parts:
        out, in_tok, out_tok, model = _summarize_chunk("\n".join(part))
        partials.append(out)
        total_in += in_tok
        total_out += out_tok
    combined = "\n\n".join(p.summary_md for p in partials)
    final, in_tok, out_tok, model = _summarize_chunk(
        f"RINGKASAN BAGIAN:\n{combined}"
    )
    total_in += in_tok
    total_out += out_tok
    # Action items digabung dari semua bagian (dedupe per task).
    seen: set[str] = set()
    action_items: list[ActionItem] = []
    for item in [a for p in partials for a in p.action_items] + final.action_items:
        key = item.task.strip().lower()
        if key not in seen:
            seen.add(key)
            action_items.append(item)
    return SummaryResult(
        summary_md=final.summary_md,
        action_items=action_items,
        model=model,
        input_tokens=total_in,
        output_tokens=total_out,
    )
