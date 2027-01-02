"""Translate a validated customer request into a complete, unapproved basket."""

import json
from hashlib import sha256

from backend import qumi_bridge
from backend.config import settings
from backend.conversations import (
    NEGATED_CANCELLATION,
    is_separate_order_request,
    mentioned_order_number,
)
from backend.pickup import IST, resolve_pickup
from backend.quantities import AMBIGUOUS_COUNT
from backend.qumi_contract import validate_proposal
from backend.review import frozen_items, quote


def request_digest(value):
    # A rejected basket becomes a clarification. Replay identity must still
    # describe the original request including the supplied summary.
    normalized = dict(value or {})
    if isinstance(normalized.get("items"), list):
        normalized["items"] = sorted(
            normalized["items"], key=lambda item: json.dumps(item, sort_keys=True)
        )
    return sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()


def catalog(products, reference):
    return {
        "date": reference.astimezone(IST).date().isoformat(),
        "dishes": [
            {"dish_id": p.dish_id, "name": p.name}
            for p in products.values()
            if p.active
        ],
        # Finishing slots are distinct from pickup hours.
        "slots": [],
    }


def resolve_basket(proposal, original):
    """Input quantities are keyed by verified dish number. Never mutate the input."""
    desired = dict(original)
    for line in proposal.get("items", []):
        op, dish = line["op"], line["dish_id"]
        count = line.get("quantity")
        if op in ("subtract", "remove", "replace"):
            source = line["replaces_dish_id"] if op == "replace" else dish
            available = desired.get(source, 0)
            remove = (
                count if op == "subtract" else line.get("replace_quantity") or available
            )
            if not available or remove > available:
                raise ValueError("Check the original item and quantity to remove.")
            if remove == available:
                del desired[source]
            else:
                desired[source] -= remove
        if op == "set":
            desired[dish] = count
        elif op in ("add", "replace"):
            desired[dish] = desired.get(dish, 0) + count
    if not desired:
        raise ValueError("Removing the last item requires cancellation review.")
    if len(desired) > 4 or any(qty < 1 or qty > 100 for qty in desired.values()):
        raise ValueError(
            "Review the basket. A bakery order allows four lines and 100 units per line."
        )
    return desired


def clarification(question, catalogue):
    return validate_proposal(
        {
            "intent": "clarify",
            "summary_en": "Clarification needed.",
            "question": question,
        },
        catalogue,
    )


def prepare(db, proposal, turn, products, active, reference, language, supplied=None):
    """Only populate a review. Changes and cancellations stay in the existing owner workflow."""
    menu = catalog(products, reference)
    by_id = {p.dish_id: p for p in products.values() if p.active}
    snapshots = {o.order_number: frozen_items(db, o) for o in active}
    text = proposal.source
    resolved = resolve_pickup(text, reference, settings.minimum_pickup_notice_minutes)
    context = {
        "received_at": reference.astimezone(IST).isoformat(),
        "resolved_pickup_ist": resolved.value,
        "language": language,
        "orders": [
            {
                "order_id": o.order_number,
                "pickup": o.pickup,
                "items": [
                    {"dish_id": products[i["sku"]].dish_id, "quantity": i["quantity"]}
                    for i in snapshots[o.order_number]
                ],
            }
            for o in active
        ],
    }
    if supplied is None:
        value = qumi_bridge.extract(
            text, menu, reference.astimezone(IST).date(), context=context
        )
    else:
        value = validate_proposal(supplied, menu)
    if AMBIGUOUS_COUNT.search(text) and value["intent"] != "clarify":
        value = clarification("Please confirm the exact quantity.", menu)
    if value.get("clear_slot"):
        raise ValueError(
            "Please confirm the pickup time. Finishing slots require the Qumi desk."
        )
    kind = value["intent"]
    if kind == "clarify":
        if value.get("order_id") is not None and value["order_id"] not in snapshots:
            raise ValueError("Please confirm the order number.")
        turn.qumi_proposal = value
        turn.intent, turn.question = "unclear", value["question"]
        return {}
    intent = {"create": "order", "change": "change", "cancel": "cancel"}[kind]
    if kind == "create" and active and not is_separate_order_request(text):
        turn.duplicate = True
    if kind == "cancel" and NEGATED_CANCELLATION.search(text):
        raise ValueError("Should this order stay as booked?")
    target = None
    if kind in ("change", "cancel"):
        choices = active
        number = mentioned_order_number(text)
        if value.get("order_id") is not None and value["order_id"] != number:
            raise ValueError("Please confirm the order number.")
        if number is not None:
            choices = [o for o in active if o.order_number == number]
        if len(choices) != 1:
            raise ValueError("Which order in this conversation should change?")
        target = choices[0]
    if kind == "cancel":
        turn.qumi_proposal = value
        turn.intent = "cancel"
        turn.question = "Confirm the cancellation and review the balance."
        turn.target_id, turn.base_revision = target.id, target.revision
        return {"mode": "ai"}
    old = {
        products[i["sku"]].dish_id: i
        for i in (snapshots[target.order_number] if target else [])
    }
    desired = resolve_basket(value, {key: i["quantity"] for key, i in old.items()})
    if desired.keys() - by_id.keys():
        raise ValueError("An existing item is unavailable. Review the basket.")
    pickup = resolved.value
    if (
        not pickup
        and target
        and not resolved.specified
        and not value.get("pickup_date")
    ):
        pickup = target.pickup
    if value.get("pickup_date") and pickup and value["pickup_date"] != pickup[:10]:
        raise ValueError("Please confirm the requested pickup date and exact time.")
    notes = value.get("notes")
    if notes is not None and (notes not in text or len(notes) > 250):
        raise ValueError("Please confirm the exact inscription or notes.")
    if notes is None:
        notes = target.notes if target else ""
    if target:
        if desired == {key: i["quantity"] for key, i in old.items()} and (
            pickup == target.pickup and notes == target.notes
        ):
            raise ValueError("No change detected. What should be different?")
        turn.target_id, turn.base_revision = target.id, target.revision
    turn.items = [
        old[key]
        if key in old and old[key]["quantity"] == qty
        else quote(by_id[key], qty)
        for key, qty in desired.items()
    ]
    turn.qumi_proposal = value
    turn.intent = intent
    # Never use model output as the owner's saved quote. Require the standard edit step.
    turn.question = (
        "Check the proposed quantities and save the price for review."
        if pickup
        else "Please confirm the pickup date and exact time."
    )
    first = turn.items[0]
    return {
        "sku": first["sku"],
        "quantity": first["quantity"],
        "unit_paise": first["unit_paise"],
        "pickup": pickup,
        "notes": notes,
        "mode": "ai",
    }
