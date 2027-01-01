"""Review rules shared by new messages and owner edits."""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.conversations import (
    AMBIGUOUS_COUNT,
    NEGATED_CANCELLATION,
    Conversation,
    supported_line,
)
from backend.models import Order, Product, Proposal, Turn
from backend.pickup import resolve_pickup


def active_orders(db: Session, turn: Turn) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .join(Turn, Turn.proposal_id == Order.proposal_id)
            .where(
                Order.workspace_id == turn.workspace_id,
                Turn.thread_id == turn.thread_id,
                Order.stage == "confirmed",
            )
        )
    )


def pending_orders(db: Session, turn: Turn) -> list[tuple[Proposal, Turn]]:
    rows = db.execute(
        select(Proposal, Turn)
        .join(Turn, Turn.proposal_id == Proposal.id)
        .where(
            Turn.workspace_id == turn.workspace_id,
            Turn.thread_id == turn.thread_id,
            Turn.target_id.is_(None),
            Turn.intent == "order",
            Turn.duplicate.is_(False),
            Proposal.status == "draft",
            Proposal.sku.is_not(None),
            Proposal.quantity.is_not(None),
        )
        .limit(2)
    )
    return [(proposal, prior_turn) for proposal, prior_turn in rows]


def frozen_items(db: Session, order: Order) -> list[dict]:
    if order.items:
        return order.items
    original = db.get(Proposal, order.proposal_id)
    return [
        {
            "sku": original.sku,
            "quantity": order.quantity,
            "product": order.product,
            "unit_paise": original.unit_paise,
        }
    ]


def quote(product: Product, quantity: int) -> dict:
    return {
        "sku": product.sku,
        "product": product.name,
        "quantity": quantity,
        "unit_paise": product.price_paise,
    }


def apply_conversation(
    db: Session,
    proposal: Proposal,
    turn: Turn,
    result: Conversation,
    products: dict[str, Product],
    active: list[Order],
    previous: tuple[Proposal, Turn] | None = None,
    reference: datetime | None = None,
    pending: tuple[Proposal, Turn] | None = None,
) -> dict:
    """Build a proposed snapshot. Never mutate a confirmed order here."""
    turn.intent = result.intent
    if result.intent == "cancel" and NEGATED_CANCELLATION.search(proposal.source):
        turn.intent = "unclear"
        turn.question = "Please confirm whether the order should stay or change."
        return {}
    if result.intent not in ("change", "order"):
        turn.question = {
            "enquiry": "Would you like to place an order? Please confirm the item, quantity and pickup time.",
            "cancel": "Which order do you want to cancel? Please confirm before we make any changes.",
            "claim": "Which order is this payment for? Please share the payment reference.",
            "unclear": "Could you confirm the item, quantity and exact pickup date and time?",
        }[result.intent]
        return {}
    if result.intent == "change" and len(active) != 1 and pending is None:
        turn.question = (
            "Which order should change? Please confirm the product and pickup date."
        )
        return {}
    if result.intent == "order" and active:
        turn.duplicate = True
    target = active[0] if result.intent == "change" and pending is None else None
    baseline = target
    items = {item["sku"]: item for item in frozen_items(db, target)} if target else {}
    evidence = {}
    if pending:
        baseline, pending_turn = pending
        items = {item["sku"]: item for item in pending_turn.items}
        evidence = {**pending_turn.evidence, "prior_proposal": {"id": baseline.id, "revision": baseline.version}}
    if target:
        turn.target_id = target.id
        turn.base_revision = target.revision
        evidence = {"prior_order": {"id": target.id, "revision": target.revision}}
        if previous:
            prior_draft, prior_turn = previous
            if (
                prior_turn.target_id == target.id
                and prior_turn.base_revision == target.revision
            ):
                items = {item["sku"]: item for item in prior_turn.items}
                baseline = prior_draft
                evidence = dict(prior_turn.evidence)
                evidence["prior_proposal"] = {
                    "id": prior_draft.id,
                    "revision": prior_draft.version,
                }
    source = proposal.source
    if AMBIGUOUS_COUNT.search(source):
        turn.question = "Could you confirm the item, quantity and exact pickup date and time?"
        return {}
    names = {sku: product.name for sku, product in products.items()}
    existing_cake_sizes = {sku for sku in items if sku.startswith("cake-")}
    proposed_cake_sizes = {line.sku for line in result.lines if line.sku.startswith("cake-")}
    seen = set()
    for line in result.lines:
        if line.sku in seen or not supported_line(line, source, names):
            turn.question = "Please confirm the exact product, size and quantity."
            return {}
        seen.add(line.sku)
        if line.operation == "remove":
            if line.sku not in items:
                turn.question = "Which item should be removed?"
                return {}
            items.pop(line.sku)
            evidence.pop("item:" + line.sku, None)
            continue
        else:
            quantity = line.quantity
            if not quantity:
                turn.question = "How many would you like?"
                return {}
            if line.operation == "add" and line.sku in items:
                quantity += items[line.sku]["quantity"]
            if quantity > 100:
                turn.question = "Please confirm a quantity of up to 100."
                return {}
            if (
                baseline and line.operation == "set" and line.sku.startswith("cake-")
                and len(existing_cake_sizes) == len(proposed_cake_sizes) == 1
                and line.sku not in existing_cake_sizes
            ):
                old_size = next(iter(existing_cake_sizes))
                items.pop(old_size, None)
                evidence.pop("item:" + old_size, None)
            items[line.sku] = quote(products[line.sku], quantity)
        evidence["item:" + line.sku] = {"message_id": proposal.id, "quote": line.quote}
    if not items:
        turn.question = "Please confirm the items. Removing the last item requires a cancellation review."
        return {}
    resolved = resolve_pickup(source, reference or datetime.now(UTC), settings.minimum_pickup_notice_minutes)
    pickup = resolved.value
    if result.pickup and (result.pickup != pickup or not result.time_quote or result.time_quote not in source):
        pickup = None
    if pickup:
        evidence["pickup"] = {"message_id": proposal.id, "quote": resolved.quote}
    elif baseline and not resolved.specified and not result.pickup:
        pickup = baseline.pickup
    else:
        evidence.pop("pickup", None)
    if result.notes and result.notes not in source:
        turn.question = "Please confirm the exact wording for the order."
        return {}
    notes = result.notes or (baseline.notes if baseline else "")
    if result.notes:
        evidence["notes"] = {"message_id": proposal.id, "quote": result.notes}
    if baseline and not result.lines and not resolved.specified and not result.pickup and not result.notes:
        turn.question = "Which details should change?"
        return {}
    turn.items = list(items.values())
    turn.evidence = evidence
    if not pickup:
        turn.question = {
            "past": "That pickup time has passed. What future date and time works for you?",
            "ambiguous": "Which pickup date and time did you mean? Please include AM or PM where needed.",
            "invalid": "That pickup date or time is invalid. Could you confirm it?",
            "too_soon": "That pickup is too soon to prepare. What later time works for you?",
        }.get(resolved.status, "What date and time would you like to collect the order?")
    first = turn.items[0]
    return {
        "sku": first["sku"],
        "quantity": first["quantity"],
        "unit_paise": first["unit_paise"],
        "pickup": pickup,
        "notes": notes,
        "mode": "ai",
    }


def review_target(db: Session, turn: Turn, target_id: str) -> Order:
    target = next(
        (order for order in active_orders(db, turn) if order.id == target_id), None
    )
    if target is None:
        raise HTTPException(404, "Order unavailable in this conversation")
    if turn.target_id and turn.target_id != target_id:
        raise HTTPException(409, "Review the original order before changing the target")
    if turn.base_revision and target.revision != turn.base_revision:
        raise HTTPException(409, "The order has changed. Review the latest version.")
    turn.target_id = target_id
    turn.base_revision = target.revision
    turn.intent = "change"
    return target
