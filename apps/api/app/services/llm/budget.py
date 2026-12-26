"""Reserve an estimated upper cost per provider attempt, before network I/O."""

from dataclasses import dataclass
from datetime import UTC, datetime
from math import ceil

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.db import SessionLocal
from app.observability import errors_total, get_logger
from app.services.llm.base import LlmUnavailable

log = get_logger("recaps.budget")


def _micros(inputs: int, outputs: int) -> int:
    s = get_settings()
    return ceil(inputs * s.llm_input_per_million + outputs * s.llm_output_per_million)


@dataclass(frozen=True)
class Hold:
    month: str
    amount: int

    def settle(self, usage: dict | None):
        # Missing usage, a timeout or an interrupted stream keeps the full hold.
        if not self.amount or not usage:
            return
        inp = usage.get("prompt_tokens")
        out = usage.get("completion_tokens")
        if type(inp) is not int or type(out) is not int or inp < 1 or out < 0:
            return
        charged = _micros(inp, out)
        try:
            with SessionLocal() as db, db.begin():
                db.execute(text("""
                    UPDATE ai_spend SET committed = committed + :delta,
                    reported = reported + :charged WHERE month = :month
                """), {"month": self.month, "delta": charged - self.amount, "charged": charged})
        except SQLAlchemyError:
            # Do not trigger a second paid call when only accounting failed.
            log.error("llm_budget_settle_failed")
            errors_total.labels(code="budget_settle").inc()


def reserve(messages: list[dict], max_tokens: int) -> Hold:
    s = get_settings()
    limit = int(s.llm_monthly_usd * 1_000_000)
    if not limit and s.is_dev:
        return Hold("", 0)
    # Byte allowance plus message framing. Provider billing remains authoritative.
    inputs = 64 + sum(32 + len(m["content"].encode("utf-8")) for m in messages)
    amount = _micros(inputs, max_tokens)
    month = datetime.now(UTC).strftime("%Y-%m")
    if not limit or min(s.llm_input_per_million, s.llm_output_per_million) <= 0:
        raise LlmUnavailable("Anggaran AI belum dikonfigurasi.")
    try:
        with SessionLocal() as db, db.begin():
            db.execute(text("""
                INSERT INTO ai_spend (month, committed, reported, attempts)
                VALUES (:month, 0, 0, 0) ON CONFLICT (month) DO NOTHING
            """), {"month": month})
            result = db.execute(text("""
                UPDATE ai_spend SET committed = committed + :amount, attempts = attempts + 1
                WHERE month = :month AND committed <= :remaining
            """), {"month": month, "amount": amount, "remaining": limit - amount})
            if result.rowcount != 1:
                errors_total.labels(code="budget_blocked").inc()
                raise LlmUnavailable("Anggaran AI Recaps bulan ini habis.")
    except SQLAlchemyError as exc:
        raise LlmUnavailable("Anggaran AI belum dapat diperiksa.") from exc
    return Hold(month, amount)
