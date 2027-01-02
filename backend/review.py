"""Review rules shared by new messages and owner edits."""

import re
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import finance
from backend.config import settings
from backend.conversations import (
    AMBIGUOUS_COUNT,
    NEGATED_CANCELLATION,
    Conversation,
    classify_enquiry_kind,
    extract_claim_amount_paise,
    has_modification_cue,
    has_payment_claim_signal,
    is_confirmation_enquiry,
    is_separate_order_request,
    mentioned_order_number,
    supported_line,
)
from backend.languages import PRODUCTS, comparison_text
from backend.models import Order, Product, Proposal, Turn, WhatsAppInboundEvent
from backend.pickup import IST, resolve_pickup


def get_draft_meta(turn: Turn) -> dict:
    if isinstance(turn.receipt, dict) and isinstance(turn.receipt.get("_draft_meta"), dict):
        return dict(turn.receipt["_draft_meta"])
    return {}


def set_draft_meta(proposal: Proposal, turn: Turn, **updates) -> dict:
    if proposal.status != "draft":
        return get_draft_meta(turn)
    meta = get_draft_meta(turn)
    for key, value in updates.items():
        if value is not None or key in meta:
            meta[key] = value
    turn.receipt = {"_draft_meta": meta}
    return meta


def format_inr(paise: int) -> str:
    rupees, rem = divmod(abs(paise), 100)
    sign = "-" if paise < 0 else ""
    if rem:
        return f"{sign}₹{rupees:,}.{rem:02d}"
    return f"{sign}₹{rupees:,}"


def order_snapshot(db: Session, shop: str, order: Order, balances: dict | None = None) -> dict:
    acct = (balances or finance.accounts(db, shop, [order]))[order.id]
    items = frozen_items(db, order)
    return {
        "id": order.id,
        "customer": order.customer,
        "product": order.product,
        "quantity": order.quantity,
        "pickup": order.pickup,
        "notes": order.notes,
        "total_paise": order.total_paise,
        "status": order.stage,
        "revision": order.revision,
        "items": items,
        "verified_paise": acct["verified_paise"],
        "refunded_paise": acct["refunded_paise"],
        "outstanding_paise": acct["outstanding_paise"],
        "refund_due_paise": acct["refund_due_paise"],
    }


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


def thread_orders(db: Session, turn: Turn) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .join(Turn, Turn.proposal_id == Order.proposal_id)
            .where(
                Order.workspace_id == turn.workspace_id,
                Turn.thread_id == turn.thread_id,
                Order.stage != "cancelled",
            )
            .order_by(Order.pickup, Order.id)
        )
    )


def order_corroborated_by_source(
    order: Order, source: str, reference: datetime | None = None
) -> bool:
    text = comparison_text(source).casefold()
    if order.id[:8].casefold() in text:
        return True
    score = 0
    if order.notes and order.notes.strip() and order.notes.strip().casefold() in text:
        score += 2
    for item in order.items or [{"sku": "", "product": order.product, "quantity": order.quantity}]:
        sku = (item.get("sku") or "").casefold()
        pname = (item.get("product") or order.product).casefold()
        if "1.5 kg" in pname and ("1.5 kg" in text or "1.5kg" in text or "dedh" in text) or "1 kg" in pname and ("1 kg" in text or "1kg" in text) and "1.5" not in text:
            score += 2
        elif any(tok in text for tok in pname.split() if len(tok) > 3) or sku and sku in PRODUCTS and re.search(PRODUCTS[sku], text, re.IGNORECASE):
            score += 1
    if order.pickup[:10] in text:
        score += 2
    elif reference is not None:
        resolved = resolve_pickup(source, reference)
        if resolved.value and resolved.value == order.pickup:
            score += 2
        elif resolved.value and resolved.value[:10] == order.pickup[:10]:
            score += 1
    hour_24 = int(order.pickup[11:13])
    hour_12 = hour_24 % 12 or 12
    if re.search(rf"\b{hour_12}\s*(?:baje|pm|am|बजे)\b", text, re.IGNORECASE):
        score += 1
    return score >= 2


def find_context_orders(
    db: Session,
    shop: str,
    turn: Turn,
    customer_name: str,
    source: str,
    reference: datetime | None = None,
    linked_customer_id: str | None = None,
) -> tuple[list[Order], bool]:
    """Resolve candidate non-cancelled orders using thread, verified customer ID, or corroborated details."""
    in_thread = thread_orders(db, turn)
    if in_thread:
        return in_thread, True
    if linked_customer_id:
        customer_threads = list(
            db.scalars(
                select(WhatsAppInboundEvent.linked_thread_id)
                .where(
                    WhatsAppInboundEvent.workspace_id == shop,
                    WhatsAppInboundEvent.linked_customer_id == linked_customer_id,
                    WhatsAppInboundEvent.linked_thread_id.is_not(None),
                )
            )
        )
        if customer_threads:
            cust_orders = list(
                db.scalars(
                    select(Order)
                    .join(Turn, Turn.proposal_id == Order.proposal_id)
                    .where(
                        Order.workspace_id == shop,
                        Turn.thread_id.in_(set(customer_threads)),
                        Order.stage != "cancelled",
                    )
                    .order_by(Order.pickup, Order.id)
                )
            )
            if cust_orders:
                return cust_orders, True
    workspace_named = list(
        db.scalars(
            select(Order)
            .where(
                Order.workspace_id == shop,
                Order.customer == customer_name,
                Order.stage != "cancelled",
            )
            .order_by(Order.pickup, Order.id)
        )
    )
    corroborated = [
        o for o in workspace_named if order_corroborated_by_source(o, source, reference)
    ]
    if corroborated:
        return corroborated, True
    return workspace_named, False


def _filter_matching_orders(
    orders_list: list[Order], source: str, reference: datetime | None = None
) -> list[Order]:
    number = mentioned_order_number(source)
    if number is not None:
        return [o for o in orders_list if o.order_number == number]
    if reference:
        resolved = resolve_pickup(source, reference)
        if resolved.value:
            return [o for o in orders_list if o.pickup == resolved.value]
    if len(orders_list) <= 1:
        return orders_list
    matched = [o for o in orders_list if order_corroborated_by_source(o, source, reference)]
    return matched if matched else orders_list


def _same_hour_reference(source: str, baseline_pickup: str, reference: datetime | None) -> bool:
    if not baseline_pickup or len(baseline_pickup) < 16:
        return True
    text = comparison_text(source)
    resolved = resolve_pickup(source, reference or datetime.now(IST))
    if resolved.value:
        return resolved.value == baseline_pickup
    if not resolved.specified:
        return True
    try:
        base_dt = datetime.fromisoformat(baseline_pickup)
    except ValueError:
        return False
    base_hour_12 = base_dt.hour % 12 or 12
    mentions_same_hour = bool(
        re.search(rf"\b{base_hour_12}(?::\d{{2}})?\s*(?:baje|pm|am|बजे)?\b", text, re.IGNORECASE)
    )
    return mentions_same_hour and resolved.status in ("ambiguous", "missing")


def _build_enquiry_reply(
    customer: str,
    source: str,
    products: dict[str, Product],
    matched_snap: dict | None,
    candidate_count: int,
    enquiry_kind: str,
) -> str:
    if matched_snap:
        stage_word = {
            "confirmed": "confirmed",
            "preparing": "currently being prepared",
            "ready": "ready for pickup",
            "fulfilled": "already fulfilled",
        }.get(matched_snap["status"], matched_snap["status"])
        items_str = (
            ", ".join(f"{it['quantity']} × {it['product']}" for it in matched_snap["items"])
            or f"{matched_snap['quantity']} × {matched_snap['product']}"
        )
        pickup_disp = matched_snap["pickup"].replace("T", " at ") + " IST"
        note_part = f" (inscription: {matched_snap['notes']})" if matched_snap["notes"] else ""
        total_str = format_inr(matched_snap["total_paise"])
        due_str = format_inr(matched_snap["outstanding_paise"])
        verified_str = format_inr(matched_snap["verified_paise"])
        return (
            f"Hi {matched_snap['customer']}, yes — your order for {items_str} "
            f"on {pickup_disp}{note_part} is {stage_word}. "
            f"Order total {total_str}, recorded receipts {verified_str}, balance due {due_str}."
        )
    if candidate_count > 1:
        return (
            f"Hi {customer}, you have {candidate_count} active orders. "
            "Could you confirm which product and pickup date you are checking?"
        )
    return (
        f"Hi {customer}, we could not find a matching confirmed order yet. "
        "Please share your order product and pickup date so we can check."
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
    *,
    trusted_orders: list[Order] | None = None,
    trusted_corroborated: bool = True,
    ai_used: bool = True,
) -> dict:
    """Build a proposed snapshot. Never mutate a confirmed order here."""
    source = proposal.source
    shop = proposal.workspace_id
    all_candidates = trusted_orders if trusted_orders is not None else active
    matched_candidates = _filter_matching_orders(all_candidates, source, reference)
    mode_val = "ai" if ai_used else "manual"

    if result.intent == "cancel" and NEGATED_CANCELLATION.search(source):
        turn.intent = "unclear"
        turn.question = "Please confirm whether the order should stay or change."
        set_draft_meta(
            proposal,
            turn,
            reply_draft=f"Hi {proposal.customer}, please confirm if we should keep your order as booked or make a change.",
        )
        return {"mode": mode_val} if ai_used else {}

    # Detect Defect A pattern: confirmation query mis-tagged as `change` against saved baseline.
    confirmation_hit = result.intent == "enquiry"
    if (
        result.intent == "change"
        and is_confirmation_enquiry(source)
        and not has_modification_cue(source)
        and len(matched_candidates) == 1
        and trusted_corroborated
    ):
        base_cand = matched_candidates[0]
        base_skus = {it["sku"]: it["quantity"] for it in frozen_items(db, base_cand)}
        lines_match = not result.lines or all(
            line.operation == "set" and base_skus.get(line.sku) == (line.quantity or base_skus.get(line.sku))
            for line in result.lines
        )
        notes_match = not result.notes or result.notes.strip() == (base_cand.notes or "").strip()
        time_match = _same_hour_reference(source, base_cand.pickup, reference)
        if lines_match and notes_match and time_match:
            confirmation_hit = True

    if confirmation_hit:
        turn.intent = "enquiry"
        kind = classify_enquiry_kind(source)
        if kind in ("price", "availability"):
            from backend.catalogue_crm import build_catalogue_view
            from backend.orders import stock

            catalogue, _ = build_catalogue_view(db, shop, stock(db, shop))
            text = comparison_text(source).casefold()
            matches = [p for p in catalogue if p["active"] and p["name"].casefold() in text]
            if not matches:
                matches = [
                    p for p in catalogue if p["active"] and (
                        (PRODUCTS.get(p["sku"]) and re.search(PRODUCTS[p["sku"]], text))
                        or re.search(rf"\b{re.escape(p['name'].casefold().split()[-1])}s?\b", text)
                    )
                ]
            if len(matches) == 1:
                product = matches[0]
                if kind == "price":
                    reply = f"{product['name']} costs {format_inr(product['price_paise'])} per unit."
                elif product["available_units"] is None:
                    reply = "I’ll check the available stock and get back to you."
                else:
                    reply = (
                        f"Current ingredients cover up to {product['available_units']} × {product['name']}. "
                        "Please share your quantity and pickup time so we can check availability."
                    )
            else:
                turn.question = "Which product or variant would you like to check?"
                reply = turn.question
            set_draft_meta(proposal, turn, enquiry_kind=kind, reply_draft=reply)
            return {"mode": mode_val} if ai_used else {}
        eligible = matched_candidates if trusted_corroborated else []
        if len(eligible) == 1:
            matched = eligible[0]
            turn.target_id = matched.id
            turn.base_revision = matched.revision
            turn.question = None
            snap = order_snapshot(db, shop, matched)
            reply_text = _build_enquiry_reply(proposal.customer, source, products, snap, 1, kind)
            set_draft_meta(
                proposal,
                turn,
                enquiry_kind=kind,
                matched_order=snap,
                claim_candidates=[snap],
                reply_draft=reply_text,
            )
            return {"mode": mode_val} if ai_used else {}
        if len(eligible) > 1:
            snaps = [order_snapshot(db, shop, o) for o in eligible]
            turn.target_id = None
            turn.base_revision = None
            turn.question = "Multiple active orders match this conversation. Choose which order to confirm."
            reply_text = _build_enquiry_reply(proposal.customer, source, products, None, len(snaps), kind)
            set_draft_meta(
                proposal,
                turn,
                enquiry_kind=kind,
                claim_candidates=snaps,
                reply_draft=reply_text,
            )
            return {"mode": mode_val} if ai_used else {}
        # 0 verified matches (could be unlinked display-name-only candidates, price enquiry, or no order)
        fallback_snaps = [order_snapshot(db, shop, o) for o in all_candidates] if matched_candidates else []
        reply_text = _build_enquiry_reply(proposal.customer, source, products, None, 0, kind)
        if fallback_snaps:
            turn.question = "Select the matching customer order to confirm details (not matched by name alone)."
        else:
            turn.question = "No matching confirmed order was found. Please confirm item, quantity and pickup time."
        set_draft_meta(
            proposal,
            turn,
            enquiry_kind=kind,
            claim_candidates=fallback_snaps,
            reply_draft=reply_text,
        )
        return {"mode": mode_val} if ai_used else {}

    if result.intent == "claim":
        turn.intent = "claim"
        claim_paise = extract_claim_amount_paise(source)
        # Prioritize non-cancelled orders in trusted scope with outstanding balance.
        balances = finance.accounts(db, shop, all_candidates) if all_candidates else {}
        snaps = [order_snapshot(db, shop, o, balances) for o in all_candidates]
        unpaid = [s for s in snaps if s["outstanding_paise"] > 0]
        eligible_claims = unpaid if unpaid else snaps
        matched_snap = None
        if trusted_corroborated and len(eligible_claims) == 1:
            matched_snap = eligible_claims[0]
            turn.target_id = matched_snap["id"]
            turn.base_revision = matched_snap["revision"]
            turn.question = None if claim_paise else "Enter the paid amount in rupees and the payment reference to record this claim."
        elif len(eligible_claims) > 1:
            turn.question = "Multiple eligible orders exist. Select which order this payment applies to and enter the reference."
        elif not trusted_corroborated and snaps:
            turn.question = "Select the matching order and verify the customer before recording this payment claim."
        else:
            turn.question = "Which order is this payment for? Please share the payment reference."
        amt_label = format_inr(claim_paise) if claim_paise else "your payment"
        reply_text = (
            f"Hi {proposal.customer}, thank you — we have noted your payment claim for {amt_label}. "
            "Once verified against our records, your order balance will be updated."
        )
        set_draft_meta(
            proposal,
            turn,
            claim_amount_paise=claim_paise,
            claim_candidates=eligible_claims or snaps,
            matched_order=matched_snap,
            reply_draft=reply_text,
        )
        return {"mode": mode_val} if ai_used else {}

    if result.intent == "cancel":
        turn.intent = "cancel"
        turn.question = "Which order do you want to cancel? Please confirm before we make any changes."
        eligible = [order_snapshot(db, shop, o) for o in all_candidates]
        if trusted_corroborated and len(eligible) == 1:
            turn.target_id = eligible[0]["id"]
            turn.base_revision = eligible[0]["revision"]
        set_draft_meta(
            proposal,
            turn,
            claim_candidates=eligible,
            matched_order=eligible[0] if trusted_corroborated and len(eligible) == 1 else None,
            reply_draft=f"Hi {proposal.customer}, please confirm if you definitely want us to cancel your pickup order so we can review stock and any payment adjustments.",
        )
        return {"mode": mode_val} if ai_used else {}

    if result.intent == "unclear":
        turn.intent = "unclear"
        turn.question = "Could you confirm the item, quantity and exact pickup date and time?"
        return {"mode": mode_val} if ai_used else {}

    turn.intent = result.intent
    if result.intent == "change" and len(active) != 1 and pending is None:
        turn.question = (
            "Which order should change? Please confirm the product and pickup date."
        )
        return {"mode": mode_val} if ai_used else {}
    if result.intent == "order" and active and not is_separate_order_request(source):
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
    if result.intent == "order" and proposed_cake_sizes:
        weights_in_source = {
            float(w)
            for w in re.findall(r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:kg|kilo)\b", comparison_text(source), re.IGNORECASE)
        }
        if len(weights_in_source) > len(proposed_cake_sizes):
            turn.question = "Please confirm the exact cake weight (1 kg or 1.5 kg)."
            return {}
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
    if (
        result.notes
        and result.notes not in source
        and not (baseline and result.notes.strip() == (baseline.notes or "").strip())
    ):
        turn.question = "Please confirm the exact wording for the order."
        return {}
    notes = result.notes or (baseline.notes if baseline else "")
    if result.notes and result.notes in source:
        evidence["notes"] = {"message_id": proposal.id, "quote": result.notes}
    if baseline and not result.lines and not resolved.specified and not result.pickup and not result.notes:
        turn.question = "Which details should change?"
        return {}
    turn.items = list(items.values())
    turn.evidence = evidence
    extra_claim = extract_claim_amount_paise(source) if has_payment_claim_signal(source) else None
    no_op = bool(
        target
        and list(items.values()) == frozen_items(db, target)
        and pickup == target.pickup
        and (notes or "") == (target.notes or "")
    )
    if no_op:
        turn.question = "No business details changed compared to the confirmed order; no new revision is needed."
        snap = order_snapshot(db, shop, target)
        set_draft_meta(
            proposal,
            turn,
            no_op=True,
            matched_order=snap,
            reply_draft=_build_enquiry_reply(proposal.customer, source, products, snap, 1, "confirmation"),
            **(
                {"multi_intent": True, "secondary_intents": ["claim"], "claim_amount_paise": extra_claim}
                if extra_claim
                else {}
            ),
        )
    elif extra_claim:
        set_draft_meta(
            proposal,
            turn,
            multi_intent=True,
            secondary_intents=["claim"],
            claim_amount_paise=extra_claim,
        )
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
        "mode": mode_val,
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
