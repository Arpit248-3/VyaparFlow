"""Local records only. No provider charges or payouts are initiated here."""

import hmac
import json
import os
from typing import Annotated, Literal

from fastapi import HTTPException, Request
from pydantic import Field, ValidationError
from sqlalchemy import func, select

from .db import Order, OrderLine, Payment, PaymentEvent, ProductionWork, Refund
from .orders import Input, Label, digest

Reference = Annotated[str, Field(min_length=1, max_length=180, pattern=r"^[^\x00]+$")]
Paise = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]


class PaymentInput(Input):
    request_key: Reference
    provider: Label = "manual"
    amount_paise: Paise
    provider_txn_ref: Reference | None = None
    status: Literal["pending", "captured", "failed"] | None = None


class RefundInput(Input):
    request_key: Reference
    reason: Reference
    amount_paise: Paise
    provider_refund_ref: Reference | None = None
    status: Literal["pending", "processed", "failed"] | None = None


class Webhook(Input):
    account_id: Reference = "default"
    provider_event_id: Reference
    event_type: Literal["payment.captured", "payment.failed", "refund.processed"]
    request_key: Reference | None = None
    provider_txn_ref: Reference | None = None
    provider_refund_ref: Reference | None = None
    amount_paise: Paise | None = None


async def signed_payload(request: Request):
    body = await request.body()
    secret = os.getenv("QUMI_WEBHOOK_SECRET")
    key = secret.encode() if secret else request.app.state.key
    signature = request.headers.get("X-Qumi-Signature", "")
    expected = hmac.digest(key, body, "sha256").hex()
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        raise HTTPException(401, "Invalid webhook signature.")
    try:
        payload = json.loads(body)
        return Webhook.model_validate(payload), payload
    except (ValidationError, ValueError, UnicodeError):
        raise HTTPException(422, "Invalid payment event.") from None


def resolve(db, model, ref_column, request_key, ref, *, callback=False):
    """Both supplied identifiers must agree, even if each is unique by itself."""
    by_key = (
        db.scalar(select(model).where(model.request_key == request_key))
        if request_key
        else None
    )
    by_ref = db.scalar(select(model).where(ref_column == ref)) if ref else None
    record = by_key or by_ref
    if not record:
        return None
    saved_ref = getattr(record, ref_column.key)
    if (
        (by_key and by_ref and by_key != by_ref)
        or (callback and request_key and record != by_key)
        or (ref and saved_ref != ref and (saved_ref or not callback))
    ):
        raise HTTPException(409, "Transaction identifiers conflict.")
    return record


def result(db, record, replayed):
    db.flush()
    kind = "payment" if isinstance(record, Payment) else "refund"
    fields = {
        col.name: getattr(record, col.name)
        for col in record.__table__.columns
        if col.name != "request_digest"
    }
    return {"id": record.id, kind: fields, "replayed": replayed}


def record_payment(db, key, order_id, data):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Order unavailable.")
    if order.status == "cancelled":
        raise HTTPException(409, "Order cancelled.")
    fingerprint = digest(key, "payment", [order_id, data.provider, data.amount_paise])
    prior = resolve(
        db, Payment, Payment.provider_txn_ref, data.request_key, data.provider_txn_ref
    )
    if prior:
        if prior.request_digest != fingerprint:
            raise HTTPException(409, "Payment request changed.")
        return result(db, prior, True)
    total = sum(
        line.subtotal
        for line in db.scalars(select(OrderLine).where(OrderLine.order_id == order_id))
    )
    committed = (
        db.scalar(
            select(func.sum(Payment.amount_paise)).where(
                Payment.order_id == order_id,
                Payment.status.in_(("pending", "captured")),
            )
        )
        or 0
    )
    if order.revision > 1:
        # After a reduction and refund, a later increase can require a top-up.
        committed -= (
            db.scalar(
                select(func.sum(Refund.amount_paise)).where(
                    Refund.order_id == order_id, Refund.status == "processed"
                )
            )
            or 0
        )
    if committed + data.amount_paise > total:
        raise HTTPException(
            409, "Payment exceeds the order total including pending payments."
        )
    payment = Payment(
        order_id=order_id, request_digest=fingerprint, **data.model_dump()
    )
    payment.status = data.status or (
        "captured" if data.provider == "manual" else "pending"
    )
    db.add(payment)
    return result(db, payment, False)


def record_refund(db, key, payment_id, data):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment unavailable.")
    fingerprint = digest(key, "refund", [payment_id, data.amount_paise, data.reason])
    prior = resolve(
        db,
        Refund,
        Refund.provider_refund_ref,
        data.request_key,
        data.provider_refund_ref,
    )
    if prior:
        if prior.request_digest != fingerprint:
            raise HTTPException(409, "Refund request changed.")
        return result(db, prior, True)
    if payment.status != "captured":
        raise HTTPException(409, "Only captured payments can be refunded.")
    if db.scalar(
        select(ProductionWork.id)
        .where(
            ProductionWork.order_id == payment.order_id,
            ProductionWork.complete.is_(True),
        )
        .limit(1)
    ):
        raise HTTPException(409, "Preparation already started.")
    committed = (
        db.scalar(
            select(func.sum(Refund.amount_paise)).where(
                Refund.payment_id == payment_id,
                Refund.status.in_(("pending", "processed")),
            )
        )
        or 0
    )
    if committed + data.amount_paise > payment.amount_paise:
        raise HTTPException(
            409, "Refund exceeds the captured payment including pending refunds."
        )
    refund = Refund(
        payment_id=payment_id,
        order_id=payment.order_id,
        request_digest=fingerprint,
        **data.model_dump(),
    )
    refund.status = data.status or (
        "processed" if payment.provider == "manual" else "pending"
    )
    db.add(refund)
    return result(db, refund, False)


def apply_event(db, key, provider, event, payload):
    fingerprint = digest(key, "payment-event", payload)
    prior = db.scalar(
        select(PaymentEvent).where(
            PaymentEvent.provider == provider,
            PaymentEvent.account_id == event.account_id,
            PaymentEvent.provider_event_id == event.provider_event_id,
        )
    )
    if prior:
        if prior.payload_digest != fingerprint:
            raise HTTPException(409, "Event ID reused with different data.")
        return {"status": "duplicate", "replayed": True}

    is_refund = event.event_type == "refund.processed"
    if is_refund:
        target = resolve(
            db,
            Refund,
            Refund.provider_refund_ref,
            event.request_key,
            event.provider_refund_ref,
            callback=True,
        )
        payment = db.get(Payment, target.payment_id) if target else None
    else:
        if event.provider_refund_ref:
            raise HTTPException(422, "Unexpected refund reference.")
        target = payment = resolve(
            db,
            Payment,
            Payment.provider_txn_ref,
            event.request_key,
            event.provider_txn_ref,
            callback=True,
        )
    if not payment or payment.provider != provider:
        raise HTTPException(404, "Unknown provider transaction.")
    if event.amount_paise is not None and event.amount_paise != target.amount_paise:
        raise HTTPException(409, "Transaction amount mismatch.")
    if is_refund:
        if (
            event.provider_txn_ref
            and event.provider_txn_ref != payment.provider_txn_ref
        ):
            raise HTTPException(409, "Wrong payment for this refund.")
        target.provider_refund_ref = (
            event.provider_refund_ref or target.provider_refund_ref
        )
    else:
        if event.event_type != "payment.failed" or target.status == "pending":
            target.provider_txn_ref = event.provider_txn_ref or target.provider_txn_ref
    status = event.event_type.split(".")[1]
    if target.status == "pending":
        target.status = status
    elif target.status != status and status != "failed":
        # A failed attempt may already have been replaced by another payment.
        raise HTTPException(409, "Conflicting final transaction status.")
    db.add(
        PaymentEvent(
            provider=provider,
            account_id=event.account_id,
            provider_event_id=event.provider_event_id,
            event_type=event.event_type,
            payload_digest=fingerprint,
            payload=payload,
            payment_id=payment.id,
            refund_id=target.id if is_refund else None,
        )
    )
    return {"status": "processed", "replayed": False}
