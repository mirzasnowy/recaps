"""Run once per minute. Seat availability itself changes at the exact expiry time."""

from app.db import SessionLocal
from app.services.registration import lock_registration, remove_expired


def main():
    with SessionLocal() as db, db.begin():
        lock_registration(db)
        remove_expired(db)


if __name__ == "__main__":
    main()
