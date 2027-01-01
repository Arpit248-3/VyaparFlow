"""Simulated payments and shop-local summaries. No external payment actions."""

from collections import Counter
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.interpretation import IST
from backend.models import Action, Order, Payment, Proposal, Refund, Turn


def now():
    return datetime.now(UTC)


def local_day(value: datetime) -> date:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(IST).date()


def account(order: Order, payments: list[Payment], refunds: list[Refund]):
    verified = sum(row.amount_paise for row in payments if row.status == "verified")
    refunded = sum(row.amount_paise for row in refunds)
    due = 0 if order.stage == "cancelled" else order.total_paise
    net = verified - refunded
    return {
        "verified_paise": verified,
        "refunded_paise": refunded,
        "outstanding_paise": max(0, due - net),
        "refund_due_paise": max(0, net - due),
        "claims": [
            {
                "id": row.id,
                "reference": row.reference,
                "amount_paise": row.amount_paise,
                "status": row.status,
                "provider": row.provider or "OWNER_MANUAL_RECEIPT",
                "payment_status": row.payment_status or "created",
                "verification_method": row.verification_method or "owner_manual",
                "razorpay_order_id": row.razorpay_order_id,
                "razorpay_payment_id": row.razorpay_payment_id,
                "razorpay_payment_link_id": row.razorpay_payment_link_id,
                "razorpay_payment_link_url": row.razorpay_payment_link_url,
            }
            for row in payments
        ],
    }


def accounts(db: Session, shop: str, orders: list[Order]):
    payments = list(db.scalars(select(Payment).where(Payment.workspace_id == shop)))
    refunds = list(db.scalars(select(Refund).where(Refund.workspace_id == shop)))
    return {
        order.id: account(
            order,
            [p for p in payments if p.order_id == order.id],
            [r for r in refunds if r.order_id == order.id],
        )
        for order in orders
    }


PICKUP_LIMIT = 24


def slot_units(item: dict) -> int:
    return 6 if item["sku"].startswith("cake-") or item["product"].casefold().endswith(" cake") else 1


def capacity(db: Session, shop: str, pickup: str, items: list, target: str | None):
    # A sample bakery can handle 24 units per pickup hour. A cake uses six slots.
    def load(lines):
        return sum(item["quantity"] * slot_units(item) for item in lines)

    slot = pickup[:13]
    active = db.scalars(
        select(Order).where(
            Order.workspace_id == shop,
            Order.stage != "cancelled",
            Order.pickup.startswith(slot),
        )
    )
    active = list(active)
    used = sum(load(order.items or []) for order in active if order.id != target)
    current = used + sum(load(order.items or []) for order in active if order.id == target)
    requested = load(items)
    return {
        "used": used,
        "requested": requested,
        "current": current,
        "limit": PICKUP_LIMIT,
        "blocked": used + requested > PICKUP_LIMIT,
    }


def reports(db: Session, shop: str, end: date, days: int):
    orders = list(
        db.scalars(
            select(Order).where(Order.workspace_id == shop).order_by(Order.pickup)
        )
    )
    payments = list(db.scalars(select(Payment).where(Payment.workspace_id == shop)))
    refunds = list(db.scalars(select(Refund).where(Refund.workspace_id == shop)))
    balances = {
        order.id: account(
            order,
            [p for p in payments if p.order_id == order.id],
            [r for r in refunds if r.order_id == order.id],
        )
        for order in orders
    }
    pending = db.execute(
        select(Proposal, Turn)
        .join(Turn, Turn.proposal_id == Proposal.id)
        .where(Proposal.workspace_id == shop, Proposal.status == "draft")
    ).all()
    prep_actions = list(db.scalars(
        select(Action).where(Action.workspace_id == shop, Action.kind == "prepare")
    ))
    result = []
    for offset in reversed(range(days)):
        day = end - timedelta(days=offset)
        scheduled = [o for o in orders if o.pickup[:10] == day.isoformat()]
        active = [o for o in scheduled if o.stage != "cancelled"]
        counts = Counter(order.stage for order in scheduled)
        consumed = Counter()
        for action in prep_actions:
            if local_day(action.created_at) == day:
                for item in action.outcome.get("consumed", []):
                    consumed[item["ingredient"], item["unit"]] += item["amount"]
        receipts = [
            p
            for p in payments
            if p.status == "verified" and local_day(p.verified_at) == day
        ]
        settled = [r for r in refunds if local_day(r.recorded_at) == day]
        tasks = []
        for order in orders:
            balance = balances[order.id]
            if (
                order.stage in ("confirmed", "preparing", "ready")
                and order.pickup[:10] <= day.isoformat()
            ):
                tasks.append(
                    {
                        "order_id": order.id,
                        "reason": "pickup" if order.stage == "ready" else "prepare",
                        "customer": order.customer,
                        "pickup": order.pickup,
                    }
                )
            for reason in ("outstanding_paise", "refund_due_paise"):
                if balance[reason] and local_day(order.created_at) <= day:
                    tasks.append(
                        {
                            "order_id": order.id,
                            "reason": reason,
                            "customer": order.customer,
                            "amount_paise": balance[reason],
                        }
                    )
        for payment in payments:
            if (
                payment.status == "reported"
                and (payment.provider or "OWNER_MANUAL_RECEIPT") == "OWNER_MANUAL_RECEIPT"
                and local_day(payment.reported_at) <= day
            ):
                tasks.append(
                    {
                        "order_id": payment.order_id,
                        "reason": "verify",
                        "amount_paise": payment.amount_paise,
                    }
                )
        for proposal, turn in pending:
            if local_day(proposal.created_at) <= day:
                tasks.append(
                    {
                        "message_id": proposal.id,
                        "customer": proposal.customer,
                        "reason": turn.question or "review",
                    }
                )
        priority = {"pickup": 0, "prepare": 1, "verify": 2, "refund_due_paise": 3, "outstanding_paise": 5}
        tasks.sort(key=lambda task: (priority.get(task["reason"], 4), task.get("pickup", "")))
        result.append(
            {
                "date": day.isoformat(),
                "due_order_ids": [o.id for o in active],
                "created_order_ids": [
                    o.id for o in orders if local_day(o.created_at) == day
                ],
                "due_paise": sum(o.total_paise for o in active),
                "order_counts": dict(counts),
                "consumed": [
                    {"ingredient": ingredient, "unit": unit, "amount": amount}
                    for (ingredient, unit), amount in sorted(consumed.items())
                ],
                "verified_paise": sum(p.amount_paise for p in receipts),
                "verified_by_provider": {
                    prov: sum(
                        p.amount_paise
                        for p in receipts
                        if (p.provider or "OWNER_MANUAL_RECEIPT") == prov
                    )
                    for prov in (
                        "RAZORPAY_TEST_MODE",
                        "LOCAL_SIMULATED_MOCK",
                        "OWNER_MANUAL_RECEIPT",
                    )
                },
                "outstanding_paise": sum(
                    balances[o.id]["outstanding_paise"] for o in active
                ),
                "refund_due_paise": sum(
                    balances[o.id]["refund_due_paise"]
                    for o in orders
                    if local_day(o.created_at) <= day
                ),
                "refunded_paise": sum(r.amount_paise for r in settled),
                "receipt_ids": [p.id for p in receipts],
                "refund_ids": [r.id for r in settled],
                "tasks": tasks,
            }
        )
    return result
