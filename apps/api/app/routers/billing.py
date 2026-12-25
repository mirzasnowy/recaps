"""Billing sandbox Stripe test mode (Bagian 13.5).

Checkout lewat API Stripe (httpx) bila STRIPE_SECRET_KEY ada; bila tidak,
503 billing_not_configured yang jujur. Plan hanya berubah dari webhook
terverifikasi tanda tangan HMAC skema Stripe, idempotent via stripe_events.
"""

import hashlib
import hmac
import json
import time
import uuid

import httpx
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.errors import ApiError
from app.models import StripeEvent, StripeSubscription, User
from app.observability import get_logger
from app.schemas import CheckoutIn

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])
log = get_logger("recaps.billing")


@router.post("/checkout")
def create_checkout(
    payload: CheckoutIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if user.plan == "plus":
        raise ApiError(409, "already_plus", "Paket Plus sudah aktif.")
    if not settings.billing_ready:
        raise ApiError(
            503, "billing_not_configured", "Pembayaran belum tersedia."
        )
    origin = settings.allowed_origins[0] if settings.allowed_origins else ""
    form = {
        "mode": "subscription",
        "line_items[0][price]": settings.stripe_price_plus,
        "line_items[0][quantity]": "1",
        "success_url": f"{origin}/app/usage?checkout=success",
        "cancel_url": f"{origin}/app/usage?checkout=cancelled",
        "client_reference_id": str(user.id),
        "metadata[user_id]": str(user.id),
        "metadata[price_id]": settings.stripe_price_plus,
        "subscription_data[metadata][user_id]": str(user.id),
    }
    if user.stripe_customer_id:
        form["customer"] = user.stripe_customer_id
    else:
        form["customer_email"] = user.email
    try:
        with httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0)) as client:
            resp = client.post(
                "https://api.stripe.com/v1/checkout/sessions",
                headers={"Authorization": f"Bearer {settings.stripe_secret_key}"},
                data=form,
            )
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, KeyError) as exc:
        raise ApiError(502, "billing_provider_error", "Stripe tidak terjangkau.") from exc
    return {"checkout_url": data["url"], "session_id": data.get("id")}


def verify_stripe_signature(payload: bytes, header: str, secret: str) -> bool:
    """Skema Stripe: header t=<ts>,v1=<hmac_sha256(secret, f'{ts}.' + payload)>."""
    parts = dict(
        item.split("=", 1) for item in header.split(",") if "=" in item
    )
    timestamp = parts.get("t", "")
    signature = parts.get("v1", "")
    if not timestamp or not signature:
        return False
    try:
        if abs(time.time() - int(timestamp)) > 300:
            return False
    except ValueError:
        return False
    signed = timestamp.encode() + b"." + payload
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.stripe_webhook_secret or (not settings.is_dev and not settings.billing_ready):
        raise ApiError(
            503, "billing_not_configured", "Webhook billing belum dikonfigurasi."
        )
    payload = await request.body()
    header = request.headers.get("stripe-signature", "")
    if not verify_stripe_signature(payload, header, settings.stripe_webhook_secret):
        raise ApiError(400, "invalid_signature", "Tanda tangan webhook tidak valid.")
    try:
        event = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ApiError(400, "invalid_payload", "Payload webhook tidak valid.") from exc

    if not isinstance(event, dict) or not isinstance(event.get("id"), str) or not event["id"]:
        raise ApiError(400, "invalid_payload", "Event tidak valid.")
    if event.get("livemode") is not settings.billing_live:
        raise ApiError(400, "wrong_mode", "Mode pembayaran tidak cocok.")
    event_type = event.get("type")
    if not isinstance(event_type, str):
        raise ApiError(400, "invalid_payload", "Jenis event tidak valid.")
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    claimed = db.scalar(insert(StripeEvent).values(
        id=event["id"], type=event_type,
    ).on_conflict_do_nothing(index_elements=["id"]).returning(StripeEvent.id))
    if claimed is None:
        return {"ok": True, "duplicate": True}

    checkout = event_type in (
        "checkout.session.completed", "checkout.session.async_payment_succeeded",
    )
    cancelled = event_type in ("customer.subscription.deleted", "customer.subscription.canceled")
    if checkout or cancelled:
        data = event.get("data")
        obj = data.get("object") if isinstance(data, dict) else None
        if not isinstance(obj, dict):
            raise ApiError(400, "invalid_payload", "Objek pembayaran tidak valid.")
        if cancelled or obj.get("payment_status") == "paid":
            _update_subscription(db, obj, cancelled)
    db.commit()
    log.info("stripe_webhook_processed", event_type=event_type)
    return {"ok": True, "duplicate": False}


def _update_subscription(db: Session, obj: dict, cancelled: bool) -> None:
    mismatch = ApiError(400, "billing_mismatch", "Data langganan tidak cocok.")
    customer = obj.get("customer")
    sub_id = obj.get("id" if cancelled else "subscription")
    if not isinstance(customer, str) or not customer.startswith("cus_"):
        raise mismatch
    if not isinstance(sub_id, str) or not sub_id.startswith("sub_"):
        raise mismatch

    # Serialize concurrent events for a previously unseen subscription. A delete
    # arriving before checkout is a tombstone and must never reactivate Plus.
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    db.execute(insert(StripeSubscription).values(
        id=sub_id, customer_id=customer, cancelled=cancelled,
    ).on_conflict_do_nothing(index_elements=["id"]))
    sub = db.get(StripeSubscription, sub_id, with_for_update=True)
    if sub.customer_id != customer:
        raise mismatch
    if cancelled:
        sub.cancelled = True
        if sub.user_id is None:
            return
        user = db.get(User, sub.user_id, with_for_update=True)
        if user.stripe_customer_id != customer:
            raise mismatch
        db.flush()
        active = db.scalar(select(StripeSubscription.id).where(
            StripeSubscription.user_id == user.id, StripeSubscription.cancelled.is_(False),
        ).limit(1))
        if not active:
            user.plan = "free"
        return

    metadata = obj.get("metadata")
    price = get_settings().stripe_price_plus
    if (not isinstance(metadata, dict) or obj.get("mode") != "subscription"
            or not price or metadata.get("price_id") != price
            or metadata.get("user_id") != obj.get("client_reference_id")):
        raise mismatch
    try:
        uid = uuid.UUID(str(metadata.get("user_id")))
    except ValueError as exc:
        raise mismatch from exc
    user = db.get(User, uid, with_for_update=True)
    if (user is None or sub.user_id not in (None, uid)
            or user.stripe_customer_id not in (None, customer)):
        raise mismatch
    if sub.cancelled:
        return
    owner = db.scalar(select(User.id).where(User.stripe_customer_id == customer))
    if owner is not None and owner != uid:
        raise mismatch
    sub.user_id = uid
    user.stripe_customer_id = customer
    user.plan = "plus"
