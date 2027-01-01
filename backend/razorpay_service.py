"""Razorpay Test Mode and Local Deterministic Payment Simulator."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import finance
from backend.config import settings
from backend.limits import charge
from backend.models import Order, Payment, PaymentWebhookEvent, Refund, Turn
from backend.orders import (
    Db,
    Shop,
    lock_workspace,
    payment_order,
    protect_write,
    receipt,
)

logger = logging.getLogger("uvicorn.error")

LOCAL_SIMULATOR_KEY_SECRET = "vyaparflow-local-sim-checkout-hmac-key"
LOCAL_SIMULATOR_WEBHOOK_SECRET = "vyaparflow-local-sim-webhook-hmac-key"

RAZORPAY_API_BASE = "https://api.razorpay.com/v1"

PAYMENT_STATUS_RANK = {
    "created": 1,
    "authorized": 2,
    "failed": 2,
    "captured": 3,
    "partially_refunded": 4,
    "refunded": 5,
}

razorpay_router = APIRouter(
    prefix="/api/payments/razorpay", dependencies=[Depends(protect_write)]
)
razorpay_webhook_router = APIRouter(prefix="/api/payments/razorpay")


def _mode_and_secrets() -> tuple[str, str | None, str, str | None]:
    key_id = (settings.razorpay_key_id or "").strip()
    key_secret = (
        settings.razorpay_key_secret.get_secret_value().strip()
        if settings.razorpay_key_secret
        else ""
    )
    webhook_secret = (
        settings.razorpay_webhook_secret.get_secret_value().strip()
        if settings.razorpay_webhook_secret
        else ""
    )
    if key_id.casefold().startswith("rzp_" + "live_"):
        raise HTTPException(
            500, "Live Razorpay keys are blocked in local mode; use Test Mode only."
        )
    if key_id and not key_id.startswith("rzp_" + "test_"):
        raise HTTPException(
            500, "RAZORPAY_KEY_ID must be a Test Mode key starting with test prefix."
        )
    is_test_mode = bool(key_id and key_secret)
    if is_test_mode:
        # Never fall back to key_secret for webhook HMAC verification.
        return "RAZORPAY_TEST_MODE", key_id, key_secret, (webhook_secret or None)
    fallback_webhook = (
        webhook_secret
        or (None if settings.app_env == "production" else LOCAL_SIMULATOR_WEBHOOK_SECRET)
    )
    return "LOCAL_SIMULATED_MOCK", None, LOCAL_SIMULATOR_KEY_SECRET, fallback_webhook


def sign_hmac_sha256(secret: str, payload: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def _to_paise(amount_inr: Decimal | float | str) -> int:
    try:
        dec = Decimal(str(amount_inr).strip())
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(422, "Invalid INR amount.") from exc
    if not dec.is_finite():
        raise HTTPException(422, "Invalid INR amount.")
    return int((dec * Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _resolve_payable_paise(
    db: Session,
    shop: str,
    order_id: str,
    payment_scope: Literal["advance", "full", "balance"],
    custom_amount_inr: Decimal | float | str | None,
) -> tuple[Order, int]:
    order = payment_order(db, shop, order_id)
    if order.stage == "cancelled":
        raise HTTPException(409, "Cancelled orders cannot collect new payments.")
    balance = finance.accounts(db, shop, [order])[order.id]
    outstanding_paise = balance["outstanding_paise"]
    if outstanding_paise <= 0:
        raise HTTPException(409, "Order is already fully paid.")
    if custom_amount_inr is not None:
        requested = _to_paise(custom_amount_inr)
        if requested <= 0:
            raise HTTPException(422, "Payment amount must be greater than ₹0.")
        if requested > outstanding_paise:
            raise HTTPException(
                409, "Requested payment amount exceeds outstanding order balance."
            )
        if payment_scope in ("full", "balance") and requested != outstanding_paise:
            raise HTTPException(
                409,
                "Full or balance payment must match server-calculated outstanding amount.",
            )
        amount_paise = requested
    elif payment_scope in ("full", "balance"):
        amount_paise = outstanding_paise
    else:
        amount_paise = (
            outstanding_paise if outstanding_paise < 200 else (outstanding_paise // 2)
        )
    if amount_paise < 100:
        raise HTTPException(422, "Minimum online payment amount is ₹1.00 (100 paise).")
    return order, amount_paise


def _call_razorpay_api(
    method: str, path: str, key_id: str, key_secret: str, payload: dict
) -> dict:
    try:
        response = httpx.request(
            method,
            f"{RAZORPAY_API_BASE}{path}",
            auth=(key_id, key_secret),
            json=payload,
            timeout=12,
        )
    except httpx.HTTPError as exc:
        logger.warning("Razorpay HTTP error=%s", type(exc).__name__)
        raise HTTPException(
            502, "Could not reach Razorpay Test API. Try Local Simulated Mock or retry."
        ) from exc
    if response.status_code not in (200, 201):
        desc = "Razorpay Test API rejected the request."
        try:
            err = (response.json() or {}).get("error") or {}
            if isinstance(err.get("description"), str) and err["description"].strip():
                desc = f"Razorpay Test API error: {err['description'].strip()[:160]}"
        except Exception as exc:  # noqa: BLE001
            logger.debug("Razorpay error body parse skipped=%s", type(exc).__name__)
        raise HTTPException(
            400 if 400 <= response.status_code < 500 else 502, desc
        )
    return response.json()


class CreateRazorpayOrder(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    order_id: str = Field(min_length=1, max_length=36)
    payment_scope: Literal["advance", "full", "balance"] = "full"
    custom_amount_inr: Decimal | float | str | None = None


class CreatePaymentLink(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    order_id: str = Field(min_length=1, max_length=36)
    payment_scope: Literal["advance", "full", "balance"] = "full"
    custom_amount_inr: Decimal | float | str | None = None
    description: str = Field(default="", max_length=120)


class VerifyCheckoutSignature(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    razorpay_order_id: str = Field(min_length=3, max_length=64)
    razorpay_payment_id: str = Field(min_length=3, max_length=64)
    razorpay_signature: str = Field(min_length=16, max_length=128)


class IssueRazorpayRefund(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    payment_id: str = Field(min_length=1, max_length=36)
    amount_paise: int | None = Field(default=None, ge=100, le=100000000)
    reason: str = Field(default="Owner issued Test Mode refund", max_length=120)


class SimulatorTrigger(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    razorpay_order_id: str = Field(min_length=3, max_length=64)
    outcome: Literal["success", "failure", "pending"]
    vpa: str = Field(default="success@razorpay", max_length=80)


@razorpay_router.get("/config")
def get_razorpay_config(shop: Shop):
    mode, key_id, _, webhook_secret = _mode_and_secrets()
    return {
        "mode": mode,
        "key_id": key_id,
        "checkout_enabled": True,
        "razorpay_live_checkout": mode == "RAZORPAY_TEST_MODE",
        "webhook_secret_configured": bool(
            settings.razorpay_webhook_secret
            and settings.razorpay_webhook_secret.get_secret_value().strip()
        ),
        "accepted_test_vpas": [
            "success@razorpay",
            "failure@razorpay",
            "pending@razorpay",
        ],
        "local_simulator_ready": bool(webhook_secret),
    }


@razorpay_router.post("/orders", status_code=201)
def create_razorpay_order(
    payload: CreateRazorpayOrder, request: Request, db: Db, shop: Shop
):
    if settings.app_env == "production":
        charge(request, cost=2)
    mode, key_id, _, _ = _mode_and_secrets()
    lock_workspace(db, shop)
    order, amount_paise = _resolve_payable_paise(
        db, shop, payload.order_id, payload.payment_scope, payload.custom_amount_inr
    )
    receipt_ref = f"vf_{order.id[:12]}_{uuid4().hex[:8]}"
    if mode == "RAZORPAY_TEST_MODE":
        secret = settings.razorpay_key_secret.get_secret_value().strip()  # type: ignore[union-attr]
        remote = _call_razorpay_api(
            "POST",
            "/orders",
            key_id or "",
            secret,
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": receipt_ref[:40],
                "notes": {
                    "vyaparflow_order_id": order.id,
                    "workspace_id": shop,
                    "payment_scope": payload.payment_scope,
                },
            },
        )
        rzp_order_id = str(remote["id"])
    else:
        rzp_order_id = f"order_sim_{uuid4().hex[:14]}"

    row = Payment(
        id=str(uuid4()),
        workspace_id=shop,
        order_id=order.id,
        reference=rzp_order_id[:80],
        amount_paise=amount_paise,
        status="reported",
        reported_at=finance.now(),
        provider=mode,
        razorpay_order_id=rzp_order_id,
        currency="INR",
        payment_status="created",
        verification_method="checkout_hmac",
    )
    db.add(row)
    db.commit()
    return {
        "payment_record_id": row.id,
        "razorpay_order_id": rzp_order_id,
        "amount_paise": amount_paise,
        "currency": "INR",
        "key_id": key_id,
        "mode": mode,
        "payment_scope": payload.payment_scope,
        "prefill": {"name": order.customer},
    }


@razorpay_router.post("/payment-links", status_code=201)
def create_payment_link(
    payload: CreatePaymentLink, request: Request, db: Db, shop: Shop
):
    if settings.app_env == "production":
        charge(request, cost=2)
    mode, key_id, _, _ = _mode_and_secrets()
    lock_workspace(db, shop)
    order, amount_paise = _resolve_payable_paise(
        db, shop, payload.order_id, payload.payment_scope, payload.custom_amount_inr
    )
    desc = (
        payload.description.strip()
        or f"VyaparFlow {payload.payment_scope} for {order.customer} ({order.product})"
    )[:120]
    if mode == "RAZORPAY_TEST_MODE":
        secret = settings.razorpay_key_secret.get_secret_value().strip()  # type: ignore[union-attr]
        remote = _call_razorpay_api(
            "POST",
            "/payment_links",
            key_id or "",
            secret,
            {
                "amount": amount_paise,
                "currency": "INR",
                "description": desc,
                "customer": {"name": order.customer},
                "notes": {
                    "vyaparflow_order_id": order.id,
                    "workspace_id": shop,
                    "payment_scope": payload.payment_scope,
                },
            },
        )
        link_id = str(remote["id"])
        short_url = str(remote.get("short_url") or "")
    else:
        link_id = f"plink_sim_{uuid4().hex[:14]}"
        short_url = f"http://127.0.0.1:5173/#payments?sim_link={link_id}"

    row = Payment(
        id=str(uuid4()),
        workspace_id=shop,
        order_id=order.id,
        reference=link_id[:80],
        amount_paise=amount_paise,
        status="reported",
        reported_at=finance.now(),
        provider=mode,
        razorpay_payment_link_id=link_id,
        razorpay_payment_link_url=short_url[:255],
        currency="INR",
        payment_status="created",
        verification_method="webhook_hmac",
    )
    db.add(row)
    db.commit()
    return {
        "payment_record_id": row.id,
        "razorpay_payment_link_id": link_id,
        "short_url": short_url,
        "amount_paise": amount_paise,
        "currency": "INR",
        "mode": mode,
    }


@razorpay_router.post("/verify")
def verify_checkout_payment(
    payload: VerifyCheckoutSignature, request: Request, db: Db, shop: Shop
):
    if settings.app_env == "production":
        charge(request)
    mode, _, checkout_secret, _ = _mode_and_secrets()
    signed_message = f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}".encode()
    expected = sign_hmac_sha256(checkout_secret, signed_message)
    if not hmac.compare_digest(expected, payload.razorpay_signature.casefold()):
        raise HTTPException(
            400, "Invalid Razorpay payment signature; order balance was not modified."
        )

    lock_workspace(db, shop)
    existing_by_payment = db.scalar(
        select(Payment).where(
            Payment.workspace_id == shop,
            Payment.razorpay_payment_id == payload.razorpay_payment_id,
        )
    )
    if existing_by_payment and existing_by_payment.status == "verified":
        order = payment_order(db, shop, existing_by_payment.order_id)
        return {
            "status": "already_verified",
            "payment_id": existing_by_payment.id,
            "order": receipt(db, order, db.get(Turn, order.proposal_id).thread_id),
        }

    row = db.scalar(
        select(Payment).where(
            Payment.workspace_id == shop,
            Payment.razorpay_order_id == payload.razorpay_order_id,
        )
    )
    if not row:
        raise HTTPException(404, "Razorpay order record unavailable in this bakery.")
    if row.status == "verified" and row.razorpay_payment_id != payload.razorpay_payment_id:
        raise HTTPException(409, "This Razorpay order has already been captured.")

    order = payment_order(db, shop, row.order_id)
    row.razorpay_payment_id = payload.razorpay_payment_id
    row.status = "verified"
    row.verified_at = finance.now()
    if PAYMENT_STATUS_RANK.get(row.payment_status, 0) < PAYMENT_STATUS_RANK["captured"]:
        row.payment_status = "captured"
    row.verification_method = "checkout_hmac"
    row.provider = row.provider or mode
    order.revision += 1
    db.flush()
    out = receipt(db, order, db.get(Turn, order.proposal_id).thread_id)
    db.commit()
    return {
        "status": "captured",
        "payment_id": row.id,
        "razorpay_payment_id": payload.razorpay_payment_id,
        "verification_method": "checkout_hmac",
        "order": out,
    }


def process_razorpay_webhook_bytes(
    raw_body: bytes, signature: str, event_id: str, db: Session
) -> dict:
    mode, _, _, webhook_secret = _mode_and_secrets()
    if not webhook_secret:
        raise HTTPException(
            401,
            "RAZORPAY_WEBHOOK_SECRET is not configured; refusing key_secret fallback.",
        )
    expected = sign_hmac_sha256(webhook_secret, raw_body)
    if not signature or not hmac.compare_digest(expected, signature.casefold()):
        raise HTTPException(401, "Invalid Razorpay webhook signature.")
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "Invalid JSON webhook body.") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "Invalid Razorpay webhook payload.")

    event_type = str(data.get("event") or "").strip()
    payload_obj = data.get("payload") if isinstance(data.get("payload"), dict) else {}
    pay_ent = (
        ((payload_obj.get("payment") or {}).get("entity") or {})
        if isinstance(payload_obj.get("payment"), dict)
        else {}
    )
    ord_ent = (
        ((payload_obj.get("order") or {}).get("entity") or {})
        if isinstance(payload_obj.get("order"), dict)
        else {}
    )
    lnk_ent = (
        ((payload_obj.get("payment_link") or {}).get("entity") or {})
        if isinstance(payload_obj.get("payment_link"), dict)
        else {}
    )

    rzp_payment_id = pay_ent.get("id") if isinstance(pay_ent.get("id"), str) else None
    rzp_order_id = (
        pay_ent.get("order_id")
        if isinstance(pay_ent.get("order_id"), str)
        else (ord_ent.get("id") if isinstance(ord_ent.get("id"), str) else None)
    )
    rzp_link_id = lnk_ent.get("id") if isinstance(lnk_ent.get("id"), str) else None
    entity_amount_paise = (
        pay_ent.get("amount") or lnk_ent.get("amount_paid") or ord_ent.get("amount_paid")
    )

    event_row = PaymentWebhookEvent(
        id=str(uuid4()),
        event_id=event_id[:120],
        event_type=event_type[:64] or "unknown",
        razorpay_payment_id=rzp_payment_id,
        razorpay_order_id=rzp_order_id,
        razorpay_payment_link_id=rzp_link_id,
        signature_verified=True,
        processing_outcome="received",
    )
    try:
        with db.begin_nested():
            db.add(event_row)
            db.flush()
    except IntegrityError:
        db.rollback()
        return {"status": "duplicate_ignored", "event_id": event_id, "event": event_type}

    target: Payment | None = None
    if rzp_payment_id:
        target = db.scalar(
            select(Payment).where(Payment.razorpay_payment_id == rzp_payment_id)
        )
    if not target and rzp_order_id:
        target = db.scalar(
            select(Payment).where(Payment.razorpay_order_id == rzp_order_id)
        )
    if not target and rzp_link_id:
        target = db.scalar(
            select(Payment).where(Payment.razorpay_payment_link_id == rzp_link_id)
        )

    if not target:
        event_row.processing_outcome = "unmatched_order"
        db.commit()
        return {"status": "ignored", "event_id": event_id, "event": event_type}

    shop = target.workspace_id
    lock_workspace(db, shop)
    event_row.workspace_id = shop

    # Re-fetch under lock; also verify whether rzp_payment_id already exists on any row.
    settled_by_id = (
        db.scalar(
            select(Payment).where(
                Payment.workspace_id == shop,
                Payment.razorpay_payment_id == rzp_payment_id,
            )
        )
        if rzp_payment_id
        else None
    )
    target = settled_by_id or db.get(Payment, target.id)  # type: ignore[assignment]
    assert target is not None

    if event_type in (
        "payment.captured",
        "order.paid",
        "payment_link.paid",
        "payment_link.partially_paid",
    ):
        incoming_status = "captured"
    elif event_type == "payment.authorized":
        incoming_status = "authorized"
    elif event_type in ("payment.failed", "payment_link.cancelled", "payment_link.expired"):
        incoming_status = "failed"
    else:
        event_row.processing_outcome = "ignored"
        db.commit()
        return {"status": "ignored", "event_id": event_id, "event": event_type}

    # Partial payment on a link with a distinct payment id creates an additional captured row.
    if (
        event_type == "payment_link.partially_paid"
        and rzp_payment_id
        and target.razorpay_payment_id
        and target.razorpay_payment_id != rzp_payment_id
        and isinstance(entity_amount_paise, int)
        and entity_amount_paise > 0
    ):
        order = payment_order(db, shop, target.order_id)
        partial_row = Payment(
            id=str(uuid4()),
            workspace_id=shop,
            order_id=order.id,
            reference=f"{target.razorpay_payment_link_id}:{rzp_payment_id}"[:80],
            amount_paise=entity_amount_paise,
            status="verified",
            reported_at=finance.now(),
            verified_at=finance.now(),
            provider=target.provider or mode,
            razorpay_payment_id=rzp_payment_id,
            razorpay_payment_link_id=target.razorpay_payment_link_id,
            razorpay_payment_link_url=target.razorpay_payment_link_url,
            currency="INR",
            payment_status="captured",
            verification_method="webhook_hmac",
        )
        db.add(partial_row)
        order.revision += 1
        event_row.processing_outcome = "partial_captured"
        db.commit()
        return {"status": "captured", "event_id": event_id, "event": event_type}

    current = target.payment_status or "created"
    current_rank = PAYMENT_STATUS_RANK.get(current, 1)
    incoming_rank = PAYMENT_STATUS_RANK[incoming_status]

    if current_rank >= 3 and incoming_rank <= 3:
        event_row.processing_outcome = "already_settled_idempotent"
        db.commit()
        return {
            "status": "already_settled_idempotent",
            "event_id": event_id,
            "event": event_type,
        }
    if current == "failed" and incoming_status == "authorized":
        event_row.processing_outcome = "stale_event_ignored"
        db.commit()
        return {"status": "ignored", "event_id": event_id, "event": event_type}
    if incoming_status == current and (
        not rzp_payment_id or target.razorpay_payment_id == rzp_payment_id
    ):
        event_row.processing_outcome = "duplicate_state_ignored"
        db.commit()
        return {"status": "duplicate_ignored", "event_id": event_id, "event": event_type}

    order = payment_order(db, shop, target.order_id)
    if rzp_payment_id and not target.razorpay_payment_id:
        target.razorpay_payment_id = rzp_payment_id

    if incoming_status == "captured":
        if (
            event_type == "payment_link.partially_paid"
            and isinstance(entity_amount_paise, int)
            and 0 < entity_amount_paise < target.amount_paise
        ):
            target.amount_paise = entity_amount_paise
        target.payment_status = "captured"
        target.status = "verified"
        target.verified_at = finance.now()
        target.verification_method = "webhook_hmac"
        order.revision += 1
        event_row.processing_outcome = "captured"
    elif incoming_status == "authorized":
        target.payment_status = "authorized"
        target.status = "reported"
        target.verification_method = "webhook_hmac"
        event_row.processing_outcome = "authorized"
    else:
        target.payment_status = "failed"
        target.status = "rejected"
        target.verification_method = "webhook_hmac"
        event_row.processing_outcome = "failed"

    db.commit()
    return {"status": event_row.processing_outcome, "event_id": event_id, "event": event_type}


@razorpay_webhook_router.post("/webhook")
async def razorpay_webhook(request: Request, db: Db):
    if settings.app_env == "production":
        charge(request)
    raw_body = await request.body()
    signature = request.headers.get("x-razorpay-signature", "").strip()
    event_id = (
        request.headers.get("x-razorpay-event-id", "").strip()
        or hashlib.sha256(raw_body).hexdigest()
    )
    return process_razorpay_webhook_bytes(raw_body, signature, event_id, db)


@razorpay_router.post("/refunds")
def issue_razorpay_refund(
    payload: IssueRazorpayRefund, request: Request, db: Db, shop: Shop
):
    if settings.app_env == "production":
        charge(request, cost=2)
    mode, key_id, _, _ = _mode_and_secrets()
    lock_workspace(db, shop)
    payment = db.scalar(
        select(Payment).where(
            Payment.workspace_id == shop, Payment.id == payload.payment_id
        )
    )
    if not payment:
        raise HTTPException(404, "Payment record not found.")
    if payment.provider not in ("RAZORPAY_TEST_MODE", "LOCAL_SIMULATED_MOCK"):
        raise HTTPException(
            409, "Use manual owner refund recording for non-Razorpay receipts."
        )
    if (
        payment.status != "verified"
        or payment.payment_status not in ("captured", "partially_refunded")
        or not payment.razorpay_payment_id
    ):
        raise HTTPException(
            409, "Only captured Razorpay payments can be refunded."
        )

    order = payment_order(db, shop, payment.order_id)
    already_refunded = sum(
        r.amount_paise
        for r in db.scalars(
            select(Refund).where(
                Refund.workspace_id == shop, Refund.payment_id == payment.id
            )
        )
    )
    refundable_paise = payment.amount_paise - already_refunded
    refund_paise = refundable_paise if payload.amount_paise is None else payload.amount_paise
    if refund_paise <= 0 or refund_paise > refundable_paise:
        raise HTTPException(
            409,
            f"Refund amount exceeds remaining captured balance ({refundable_paise} paise).",
        )

    if payment.provider == "RAZORPAY_TEST_MODE":
        if mode != "RAZORPAY_TEST_MODE":
            raise HTTPException(
                409,
                "Configure RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET to refund a Test Mode transaction.",
            )
        secret = settings.razorpay_key_secret.get_secret_value().strip()  # type: ignore[union-attr]
        remote = _call_razorpay_api(
            "POST",
            f"/payments/{payment.razorpay_payment_id}/refund",
            key_id or "",
            secret,
            {"amount": refund_paise, "notes": {"reason": payload.reason}},
        )
        rzp_refund_id = str(remote["id"])
    else:
        rzp_refund_id = f"rfnd_sim_{uuid4().hex[:14]}"

    refund_row = Refund(
        id=str(uuid4()),
        workspace_id=shop,
        order_id=order.id,
        amount_paise=refund_paise,
        recorded_at=finance.now(),
        provider=payment.provider,
        razorpay_refund_id=rzp_refund_id,
        payment_id=payment.id,
        status="processed",
    )
    db.add(refund_row)
    payment.payment_status = (
        "refunded"
        if already_refunded + refund_paise >= payment.amount_paise
        else "partially_refunded"
    )
    order.revision += 1
    db.flush()
    out = receipt(db, order, db.get(Turn, order.proposal_id).thread_id)
    db.commit()
    return {
        "refund_id": refund_row.id,
        "razorpay_refund_id": rzp_refund_id,
        "amount_paise": refund_paise,
        "payment_status": payment.payment_status,
        "order": out,
    }


@razorpay_router.post("/simulator/trigger")
def simulate_razorpay_gateway(payload: SimulatorTrigger, db: Db, shop: Shop):
    if settings.app_env == "production":
        raise HTTPException(403, "Simulator endpoint is disabled in production.")
    mode, _, checkout_secret, webhook_secret = _mode_and_secrets()
    if mode != "LOCAL_SIMULATED_MOCK" or not webhook_secret:
        raise HTTPException(
            403, "Simulator only runs in LOCAL_SIMULATED_MOCK mode."
        )
    row = db.scalar(
        select(Payment).where(
            Payment.workspace_id == shop,
            Payment.razorpay_order_id == payload.razorpay_order_id,
        )
    )
    if not row:
        raise HTTPException(404, "Simulated Razorpay order not found.")
    rzp_payment_id = row.razorpay_payment_id or f"pay_sim_{uuid4().hex[:14]}"

    if payload.outcome == "success":
        sig = sign_hmac_sha256(
            checkout_secret,
            f"{payload.razorpay_order_id}|{rzp_payment_id}".encode(),
        )
        return {
            "outcome": "success",
            "vpa": payload.vpa,
            "razorpay_order_id": payload.razorpay_order_id,
            "razorpay_payment_id": rzp_payment_id,
            "razorpay_signature": sig,
        }

    event_name = "payment.failed" if payload.outcome == "failure" else "payment.authorized"
    webhook_body = json.dumps(
        {
            "entity": "event",
            "event": event_name,
            "payload": {
                "payment": {
                    "entity": {
                        "id": rzp_payment_id,
                        "order_id": payload.razorpay_order_id,
                        "amount": row.amount_paise,
                        "currency": "INR",
                        "vpa": payload.vpa,
                        "status": "failed" if payload.outcome == "failure" else "authorized",
                    }
                }
            },
        }
    ).encode("utf-8")
    wh_sig = sign_hmac_sha256(webhook_secret, webhook_body)
    event_id = f"evt_sim_{uuid4().hex[:14]}"
    result = process_razorpay_webhook_bytes(webhook_body, wh_sig, event_id, db)
    return {
        "outcome": payload.outcome,
        "vpa": payload.vpa,
        "razorpay_order_id": payload.razorpay_order_id,
        "razorpay_payment_id": rzp_payment_id,
        "webhook_result": result,
    }
