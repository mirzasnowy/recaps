"""Ringkasan dan action items dengan map-reduce serta validasi JSON."""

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
from app.services.llm.account import AccountLlm, AccountLlmUnavailable
from app.services.prompts import SUMMARY_PROMPT_VERSION, SUMMARY_SYSTEM_PROMPT

log = get_logger("recaps.summary")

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


def _call_llm(user_content: str, groq: AccountLlm | None) -> tuple[str, int, int, str]:
    client = groq or get_llm_client()
    model = groq.model_id if groq else llm_model_name("summary")
    messages = [
        {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    result = (groq.complete(messages, max_tokens=2000) if groq else
              client.complete(messages, model=model, max_tokens=2000, temperature=0.2))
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


def _summarize_chunk(
    text: str, groq: AccountLlm | None, language: str,
) -> tuple[SummaryOut, int, int, str]:
    target = {"id": "Bahasa Indonesia", "mixed": "Bahasa Indonesia", "en": "English"}.get(
        language, "otomatis",
    )
    prompt = f"Bahasa keluaran: {target}.\n\nTRANSKRIP:\n{text}"
    raw, in_tok, out_tok, model = _call_llm(prompt, groq)
    try:
        return parse_summary_json(raw), in_tok, out_tok, model
    except (ValidationError, ValueError):
        # Ulangi satu kali dengan pesan galatnya.
        raw2, in2, out2, model2 = _call_llm(
            f"{prompt}\n\nKeluarkan hanya JSON yang sesuai skema.",
            groq,
        )
        try:
            return parse_summary_json(raw2), in_tok + in2, out_tok + out2, model2
        except (ValidationError, ValueError) as exc:
            summary_parse_failures_total.inc()
            log.warning("summary_parse_failure")
            if groq:
                raise AccountLlmUnavailable(
                    "Format ringkasan dari penyedia tidak valid. Coba buat ringkasan lagi."
                ) from exc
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
        speaker = getattr(seg, "speaker", None)
        lines.append(f"[{minutes:02d}:{seconds:02d}] {speaker + ': ' if speaker else ''}{seg.text}")
    return lines


def _retain_supported_fields(items: list[ActionItem], lines: list[str]) -> list[ActionItem]:
    source = " ".join(" ".join(lines).casefold().split())

    def found(value: str | None) -> bool:
        if not value:
            return False
        pattern = re.escape(" ".join(value.casefold().split()))
        return bool(pattern and re.search(r"(?<!\w)" + pattern + r"(?!\w)", source))

    anonymous = {"pembicara", "saya", "aku", "i", "me", "speaker"}
    for item in items:
        owner = item.owner or ""
        if not found(owner) or owner.casefold() in anonymous:
            item.owner = None
        if not found(item.due):
            item.due = None
    return items


def summarize_segments(
    segments, groq: AccountLlm | None = None, *, language: str = "auto",
) -> SummaryResult:
    if not any(seg.text.strip() for seg in segments):
        return SummaryResult(
            summary_md="Belum ada ucapan yang dapat diringkas.",
            action_items=[],
            model="none",
        )
    lines = _segment_lines(segments)
    total_tokens = estimate_tokens("\n".join(lines))
    if total_tokens <= SINGLE_CALL_TOKEN_BUDGET:
        out, in_tok, out_tok, model = _summarize_chunk("\n".join(lines), groq, language)
        return SummaryResult(
            summary_md=out.summary_md,
            action_items=(_retain_supported_fields(out.action_items, lines)
                          if groq else out.action_items),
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
    model = groq.model_id if groq else llm_model_name("summary")
    for part in parts:
        out, in_tok, out_tok, model = _summarize_chunk("\n".join(part), groq, language)
        partials.append(out)
        total_in += in_tok
        total_out += out_tok
    combined = "\n\n".join(p.summary_md for p in partials)
    final, in_tok, out_tok, model = _summarize_chunk(
        f"RINGKASAN BAGIAN:\n{combined}", groq, language
    )
    total_in += in_tok
    total_out += out_tok
    # Preserve similar tasks assigned to different people or due at different times.
    seen: set[tuple[str, str, str]] = set()
    action_items: list[ActionItem] = []
    for item in [a for p in partials for a in p.action_items] + final.action_items:
        key = (item.task.strip().casefold(), (item.owner or "").strip().casefold(),
               (item.due or "").strip().casefold())
        if key not in seen:
            seen.add(key)
            action_items.append(item)
    return SummaryResult(
        summary_md=final.summary_md,
        action_items=_retain_supported_fields(action_items, lines) if groq else action_items,
        model=model,
        input_tokens=total_in,
        output_tokens=total_out,
    )
