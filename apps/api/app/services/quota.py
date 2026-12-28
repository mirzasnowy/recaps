"""Kuota reserve-then-settle (Bagian 13.3).

Cek lalu catat dalam satu transaksi yang dikunci per pengguna:
pg_advisory_xact_lock di Postgres, lock proses di SQLite (tes).
Job gagal permanen mendapat UsageEvent kompensasi negatif.
"""

import threading
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import ApiError, quota_exceeded
from app.models import PlanMeter, QaLog, UsageEvent, User
from app.plans import plan_for
from app.services import prices
from app.services.llm.account import PROVIDERS

_process_lock = threading.Lock()


class QuotaExceeded(Exception):
    pass


def month_start_utc(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def day_start_utc(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def introductory(db: Session, user: User) -> bool:
    meter = db.get(PlanMeter, user.id)
    return bool(user.plan == "free" and meter and meter.introductory)


def needs_verification(user: User) -> bool:
    settings = get_settings()
    return bool(
        not user.email_verified_at and (not settings.is_dev or settings.smtp_host)
    )


def verify_ai(user: User) -> None:
    if needs_verification(user):
        raise ApiError(403, "email_not_verified", "Verifikasi email untuk memakai AI Recaps.")


def requests_used(db: Session, user: User) -> int:
    meter = db.get(PlanMeter, user.id)
    if introductory(db, user):
        return meter.requests
    now = day_start_utc()
    if meter and meter.day == now.date().isoformat():
        return meter.daily
    # Legacy accounts can have logs before their first current-day meter.
    # BYOK usage remains visible in the log and never consumes the managed allowance.
    return db.scalar(select(func.count(QaLog.id)).where(
        QaLog.user_id == user.id, QaLog.created_at >= now,
        or_(QaLog.model.is_(None), ~or_(
            *(QaLog.model.startswith(prefix + "/") for prefix in (*PROVIDERS, "custom"))
        )),
    )) or 0


def reserve_request(db: Session, user: User) -> None:
    verify_ai(user)
    with _process_lock:
        _lock_user(db, user.id)
        meter = db.get(PlanMeter, user.id, populate_existing=True)
        used = requests_used(db, user)
        if used >= plan_for(user.plan)["asks_per_day"]:
            raise quota_exceeded(
                "Kuota AI Recaps habis. Gunakan kunci API sendiri atau Mode Privat."
            )
        if not meter:
            meter = PlanMeter(user_id=user.id, introductory=False)
            db.add(meter)
        if user.plan == "free" and meter.introductory:
            meter.requests = used + 1
        else:
            meter.day = day_start_utc().date().isoformat()
            meter.daily = used + 1
        db.commit()


def asr_seconds_used(db: Session, user_id: uuid.UUID) -> float:
    meter = db.get(PlanMeter, user_id)
    if meter and meter.introductory and db.get(User, user_id).plan == "free":
        return float(meter.seconds)
    total = db.execute(
        select(func.coalesce(func.sum(UsageEvent.amount), 0)).where(
            UsageEvent.user_id == user_id,
            UsageEvent.kind == "asr_seconds",
            UsageEvent.created_at >= month_start_utc(),
        )
    ).scalar_one()
    return float(total)


def minutes_used(db: Session, user_id: uuid.UUID) -> float:
    return asr_seconds_used(db, user_id) / 60.0


def _lock_user(db: Session, user_id: uuid.UUID) -> None:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:u))"), {"u": str(user_id)}
        )


def reserve_asr_seconds(
    db: Session, user: User, meeting_id: uuid.UUID, duration_sec: float
) -> None:
    """Pesan kuota untuk satu rapat. Idempotent per rapat: reservasi yang
    sudah tercatat untuk rapat yang sama tidak dihitung dua kali."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        _reserve_inner(db, user, meeting_id, duration_sec)
    else:
        with _process_lock:
            _reserve_inner(db, user, meeting_id, duration_sec)


def _reserve_inner(
    db: Session, user: User, meeting_id: uuid.UUID, duration_sec: float
) -> None:
    verify_ai(user)
    plan = plan_for(user.plan)
    if db.in_transaction():
        db.commit()  # reservasi mengelola transaksinya sendiri
    with db.begin():
        _lock_user(db, user.id)
        already = float(
            db.execute(
                select(func.coalesce(func.sum(UsageEvent.amount), 0)).where(
                    UsageEvent.user_id == user.id,
                    UsageEvent.meeting_id == meeting_id,
                    UsageEvent.kind == "asr_seconds",
                )
            ).scalar_one()
        )
        needed = duration_sec - already
        if needed <= 0:
            return
        meter = db.get(PlanMeter, user.id, populate_existing=True)
        used = asr_seconds_used(db, user.id)
        if used + needed > plan["minutes_per_month"] * 60:
            raise QuotaExceeded()
        if introductory(db, user):
            meter.seconds = used + needed
        db.add(
            UsageEvent(
                user_id=user.id,
                meeting_id=meeting_id,
                kind="asr_seconds",
                amount=needed,
                cost_usd=prices.asr_cost_usd(needed),
            )
        )


def compensate_asr_seconds(db: Session, user_id: uuid.UUID, meeting_id: uuid.UUID) -> None:
    """Kembalikan reservasi rapat yang gagal permanen (amount negatif)."""
    if db.in_transaction():
        db.commit()
    with db.begin():
        _lock_user(db, user_id)
        net = float(
            db.execute(
                select(func.coalesce(func.sum(UsageEvent.amount), 0)).where(
                    UsageEvent.user_id == user_id,
                    UsageEvent.meeting_id == meeting_id,
                    UsageEvent.kind == "asr_seconds",
                )
            ).scalar_one()
        )
        if net > 0:
            meter = db.get(PlanMeter, user_id, populate_existing=True)
            if meter and introductory(db, db.get(User, user_id)):
                meter.seconds = max(0, float(meter.seconds) - net)
            db.add(
                UsageEvent(
                    user_id=user_id,
                    meeting_id=meeting_id,
                    kind="asr_seconds",
                    amount=-net,
                    cost_usd=-prices.asr_cost_usd(net),
                )
            )


def record_usage(
    db: Session,
    user_id: uuid.UUID,
    kind: str,
    amount: float,
    cost_usd: float = 0.0,
    meeting_id: uuid.UUID | None = None,
) -> None:
    db.add(
        UsageEvent(
            user_id=user_id,
            meeting_id=meeting_id,
            kind=kind,
            amount=amount,
            cost_usd=cost_usd,
        )
    )
