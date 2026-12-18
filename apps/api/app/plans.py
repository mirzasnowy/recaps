"""Batas paket, persis Bagian 13.1 brief teknis."""

PLANS = {
    "free": dict(
        minutes_per_month=300,
        max_meeting_minutes=90,
        max_docs=20,
        max_kb_bytes=50_000_000,
        asks_per_day=50,
        live_sessions=1,
    ),
    "plus": dict(
        minutes_per_month=1500,
        max_meeting_minutes=180,
        max_docs=200,
        max_kb_bytes=1_000_000_000,
        asks_per_day=500,
        live_sessions=3,
    ),
}


def plan_for(name: str) -> dict:
    return PLANS.get(name, PLANS["free"])
