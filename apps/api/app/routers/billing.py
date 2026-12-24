"""Billing sandbox Stripe test mode (Bagian 13.5).

Checkout lewat API Stripe (httpx) bila STRIPE_SECRET_KEY ada; bila tidak,
503 billing_not_configured yang jujur. Plan hanya berubah dari webhook
terverifikasi tanda tangan HMAC skema Stripe, idempotent via stripe_events.
"""

import hashlib
import hmac
import json
import time

import httpx
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.errors import ApiError
from app.models import StripeEvent, User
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
    if not settings.stripe_webhook_secret:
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

    event_id = str(event.get("id", ""))
    event_type = str(event.get("type", ""))
    if not event_id:
        raise ApiError(400, "invalid_payload", "Event tanpa id.")
    existing = db.get(StripeEvent, event_id)
    if existing is not None:
        return {"ok": True, "duplicate": True}
    db.add(StripeEvent(id=event_id, type=event_type))

    obj = (event.get("data") or {}).get("object") or {}
    metadata = obj.get("metadata") or {}
    user_id = metadata.get("user_id") or obj.get("client_reference_id")
    customer_id = obj.get("customer")
    user = None
    if user_id:
        try:
            import uuid

            user = db.get(User, uuid.UUID(str(user_id)))
        except ValueError:
            user = None
    if user is None and customer_id:
        user = db.execute(
            select(User).where(User.stripe_customer_id == str(customer_id))
        ).scalar_one_or_none()

    if bool(event.get("livemode")) != settings.billing_live:
        raise ApiError(400, "wrong_mode", "Mode pembayaran tidak cocok.")
    if user is not None:
        if customer_id:
            user.stripe_customer_id = str(customer_id)
        if event_type in (
            "checkout.session.completed", "checkout.session.async_payment_succeeded"
        ) and (
            not settings.billing_live or (
                obj.get("payment_status") == "paid" and obj.get("mode") == "subscription"
                and metadata.get("price_id") == settings.stripe_price_plus
            )
        ):
            user.plan = "plus"
        elif event_type in (
            "customer.subscription.deleted",
            "customer.subscription.canceled",
        ):
            user.plan = "free"
    db.commit()
    log.info("stripe_webhook_processed", event_type=event_type)
    return {"ok": True, "duplicate": False}
