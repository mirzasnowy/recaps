"""Public seats include verified users and pending registrations younger than one hour."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import User
from app.services.account_cleanup import delete_user_data

BETA_SEATS = 20
RESERVATION_TTL = timedelta(hours=1)


def expired(user: User) -> bool:
    created = user.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return not user.is_internal and user.email_verified_at is None and (
        created + RESERVATION_TTL <= datetime.now(UTC)
    )


def remaining_seats(db: Session, *, now: datetime | None = None) -> int:
    cutoff = (now or datetime.now(UTC)) - RESERVATION_TTL
    occupied = db.scalar(select(func.count()).select_from(User).where(
        User.is_internal.is_(False),
        or_(User.email_verified_at.is_not(None), User.created_at > cutoff),
    ))
    return max(0, BETA_SEATS - occupied)


def next_seat_release_ms(db: Session, now: datetime) -> int | None:
    first = db.scalar(select(func.min(User.created_at)).where(
        User.is_internal.is_(False), User.email_verified_at.is_(None),
        User.created_at > now - RESERVATION_TTL,
    ))
    if first is None:
        return None
    if first.tzinfo is None:
        first = first.replace(tzinfo=UTC)
    return max(0, int((first + RESERVATION_TTL - now).total_seconds() * 1000))


def lock_registration(db: Session) -> None:
    # Serialize account creation through commit across all API workers.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
    else:
        # SQLite takes its writer lock even when this updates zero rows.
        db.execute(text("UPDATE users SET id = id WHERE 0"))


def remove_expired(db: Session, email: str | None = None) -> int:
    query = select(User).where(
        User.is_internal.is_(False), User.email_verified_at.is_(None),
        User.created_at <= datetime.now(UTC) - RESERVATION_TTL,
    )
    if email is not None:
        query = query.where(User.email == email)
    users = db.scalars(query).all()
    for user in users:
        delete_user_data(db, user)
        db.delete(user)
    db.flush()
    return len(users)


def require_seat(db: Session, email: str) -> None:
    lock_registration(db)
    if remaining_seats(db) == 0:
        raise ApiError(409, "registration_full", "Semua kursi beta sudah terisi.")
    remove_expired(db, email)
