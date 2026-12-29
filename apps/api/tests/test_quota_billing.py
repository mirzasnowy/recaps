"""Kuota terlampaui, konkurensi reserve, usage, webhook billing idempotent."""

import hashlib
import hmac
import json
import threading
import time
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Meeting, PlanMeter, UsageEvent, User
from app.services import quota
from tests.conftest import upload_meeting


def _seed_usage(user_id, seconds):
    with SessionLocal() as db:
        db.get(PlanMeter, uuid.UUID(user_id)).seconds = seconds
        db.add(UsageEvent(user_id=uuid.UUID(user_id), kind="asr_seconds",
                          amount=seconds, cost_usd=0))
        db.commit()


def test_quota_exceeded_meeting_fails_and_usage_endpoint(user_a):
    c, user = user_a
    _seed_usage(user["id"], 300 * 60)  # kuota free habis
    meeting_id, result = upload_meeting(c)
    assert result["status"] == "failed"
    detail = c.get(f"/api/v1/meetings/{meeting_id}").json()
    assert detail["error_code"] == "quota_exceeded"
    usage = c.get("/api/v1/usage").json()
    assert usage["minutes_used"] == 300
    assert usage["minutes_limit"] == 300
    assert usage["plan"] == "free"


def test_asks_per_day_quota_429(user_a):
    c, user = user_a
    c.post("/api/v1/documents/note",
           json={"title": "Catatan", "text": "Deadline proyek tanggal 5 Desember."})
    with SessionLocal() as db:
        from app.models import QaLog

        db.get(PlanMeter, uuid.UUID(user["id"])).requests = 50
        for _ in range(50):
            db.add(QaLog(user_id=uuid.UUID(user["id"]), question="q", answer="a"))
        db.commit()
    resp = c.post("/api/v1/ask", json={"question": "Kapan deadline?", "use_kb": True})
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "quota_exceeded"


def test_concurrent_reserve_never_exceeds_quota(user_a):
    _c, user = user_a
    user_id = uuid.UUID(user["id"])
    _seed_usage(user["id"], 299 * 60)  # sisa 60 detik
    meeting_ids = []
    with SessionLocal() as db:
        for _ in range(2):
            meeting = Meeting(user_id=user_id, title="balapan", source="upload")
            db.add(meeting)
            db.commit()
            meeting_ids.append(meeting.id)

    results = []

    def reserve(meeting_id):
        with SessionLocal() as db:
            db_user = db.get(User, user_id)
            try:
                quota.reserve_asr_seconds(db, db_user, meeting_id, 60)
                results.append("ok")
            except quota.QuotaExceeded:
                results.append("quota")

    threads = [threading.Thread(target=reserve, args=(mid,)) for mid in meeting_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert sorted(results) == ["ok", "quota"]
    with SessionLocal() as db:
        assert quota.minutes_used(db, user_id) == 300


def _stripe_signature(payload: bytes, secret: str) -> str:
    timestamp = str(int(time.time()))
    signed = timestamp.encode() + b"." + payload
    signature = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={signature}"


def test_billing_checkout_not_configured_and_webhook_idempotent(user_a, client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "stripe_price_plus", "price_fixture")
    c, user = user_a
    resp = c.post("/api/v1/billing/checkout", json={"plan": "plus"})
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "billing_not_configured"
    # Plan tidak berubah hanya karena checkout gagal/redirect.
    assert c.get("/api/v1/me").json()["user"]["plan"] == "free"

    event = {
        "id": "evt_test_123",
        "type": "checkout.session.completed",
        "livemode": False,
        "data": {"object": {
            "customer": "cus_test_123",
            "client_reference_id": user["id"],
            "mode": "subscription",
            "subscription": "sub_fixture",
            "payment_status": "paid",
            "metadata": {"user_id": user["id"], "price_id": "price_fixture"},
        }},
    }
    payload = json.dumps(event).encode()
    headers = {
        "Content-Type": "application/json",
        "Stripe-Signature": _stripe_signature(payload, "whsec_test_secret"),
    }
    resp = client.post("/api/v1/billing/webhook", content=payload, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["duplicate"] is False
    assert c.get("/api/v1/me").json()["user"]["plan"] == "plus"

    # Webhook yang sama dikirim dua kali tidak mengubah apa pun.
    resp = client.post("/api/v1/billing/webhook", content=payload, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["duplicate"] is True
    with SessionLocal() as db:
        rows = db.execute(select(User)).scalars().all()
        assert len(rows) == 1
        assert rows[0].stripe_customer_id == "cus_test_123"

    # Tanda tangan salah ditolak.
    bad = dict(headers, **{"Stripe-Signature": "t=1,v1=salah"})
    resp = client.post("/api/v1/billing/webhook", content=payload, headers=bad)
    assert resp.status_code == 400


def test_paid_access_requires_matching_subscription_and_customer(client, user_a, user_b, monkeypatch):
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "stripe_price_plus", "price_expected")
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_live_fixture")
    c, owner = user_a
    other, second = user_b
    obj = {
        "customer": "cus_fixture", "subscription": "sub_first", "payment_status": "paid",
        "mode": "subscription", "client_reference_id": owner["id"],
        "metadata": {"user_id": owner["id"], "price_id": "price_expected"},
    }

    def send(data, *, live=True, kind="checkout.session.completed"):
        payload = json.dumps({"id": str(uuid.uuid4()), "livemode": live, "type": kind,
                              "data": {"object": data}}).encode()
        return client.post("/api/v1/billing/webhook", content=payload, headers={
            "Content-Type": "application/json",
            "Stripe-Signature": _stripe_signature(payload, settings.stripe_webhook_secret),
        })

    assert send(obj, live=False).status_code == 400
    assert send(obj | {"payment_status": "unpaid"}).status_code == 200
    assert send(obj | {"mode": "payment"}).status_code == 400
    assert send(obj | {"metadata": obj["metadata"] | {"price_id": "other"}}).status_code == 400
    assert c.get("/api/v1/me").json()["user"]["plan"] == "free"
    assert send(obj).status_code == 200
    conflict = obj | {"client_reference_id": second["id"],
                      "metadata": obj["metadata"] | {"user_id": second["id"]}}
    assert send(conflict).status_code == 400
    assert send(conflict | {"subscription": "sub_another"}).status_code == 400
    assert other.get("/api/v1/me").json()["user"]["plan"] == "free"
    cancel = {"id": "sub_first", "customer": "cus_fixture"}
    kind = "customer.subscription.deleted"
    assert send(cancel | {"id": "sub_unrelated"}, kind=kind).status_code == 200
    assert c.get("/api/v1/me").json()["user"]["plan"] == "plus"
    assert send(cancel, kind=kind).status_code == 200
    assert send(obj).status_code == 200
    assert c.get("/api/v1/me").json()["user"]["plan"] == "free"
