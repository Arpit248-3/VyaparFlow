"""AI Quality Guardian — deterministic pre-approval safety and accuracy checks."""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from backend.conversations import AMBIGUOUS_COUNT
from backend.languages import CLARIFY, language_hint
from backend.models import Order, Product, Proposal, Turn
from backend.review import get_draft_meta

CURRENCY_MENTION = re.compile(
    r"(?:₹|rs\.?|inr|rupees?)\s*([0-9][0-9,]*(?:\.\d+)?)", re.IGNORECASE
)
ALLERGEN_GUARANTEE_PATTERNS = re.compile(
    r"\b(?:nut[- ]?free|no nuts?|zero nuts?|gluten[- ]?free|vegan|sugar[- ]?free|dairy[- ]?free|allergy[- ]?free|allergen[- ]?free|strictly jain|celiac)\b",
    re.IGNORECASE,
)
AMBIGUOUS_TIME_HINT = re.compile(
    r"\b(?:evening|shaam|sham|morning|subah|afternoon|dopahar|raat|night)\b",
    re.IGNORECASE,
)


def evaluate_guardian(
    db: Session,
    proposal: Proposal,
    turn: Turn,
    stock_info: dict | None,
    capacity_info: dict | None,
    total_paise: int | None,
) -> list[dict[str, str]]:
    flags: list[dict[str, str]] = []
    source = (proposal.source or "").strip()
    notes = (proposal.notes or "").strip()
    combined = f"{source}\n{notes}"
    items = turn.items or []

    # 1. Ambiguous quantity check (e.g. "do ya teen", "Do Yatine", "2-3")
    if AMBIGUOUS_COUNT.search(source) or (
        turn.question and "how many" in turn.question.casefold()
    ):
        flags.append(
            {
                "code": "AMBIGUOUS_QUANTITY",
                "severity": "block",
                "message": "Ambiguous quantity detected (e.g., range or phonetic alternative); confirm exact count with customer.",
            }
        )

    # 2. Ambiguous date/time check (period mentioned without resolved pickup clock hour)
    if (
        not proposal.pickup
        and turn.intent in ("order", "change")
        and (AMBIGUOUS_TIME_HINT.search(source) or (turn.question and "pickup" in turn.question.casefold()))
    ):
        flags.append(
            {
                "code": "AMBIGUOUS_DATETIME",
                "severity": "block",
                "message": "Ambiguous IST pickup date/time without exact hour; clarification required before approval.",
            }
        )

    # 3. Uncatalogued / hallucinated item detection
    if turn.intent == "order" and not items and not proposal.sku:
        flags.append(
            {
                "code": "UNCATEGORIZED_ITEM",
                "severity": "block",
                "message": "No matched catalogue SKU from customer request; select a valid catalogue item before approval.",
            }
        )
    elif items:
        for line in items:
            if not db.get(Product, (proposal.workspace_id, line["sku"])):
                flags.append(
                    {
                        "code": "UNCATEGORIZED_ITEM",
                        "severity": "block",
                        "message": f"Draft references unknown SKU '{line['sku']}'.",
                    }
                )

    # 4. AI/customer price override audit against authoritative DB total
    if total_paise:
        claimed_values = []
        for match in CURRENCY_MENTION.finditer(source):
            try:
                val = round(float(match.group(1).replace(",", "")) * 100)
                if val > 0:
                    claimed_values.append(val)
            except ValueError:
                continue
        if claimed_values and all(v != total_paise for v in claimed_values):
            flags.append(
                {
                    "code": "PRICE_AUTHORITATIVE_DB",
                    "severity": "warn",
                    "message": (
                        f"Message mentions price {claimed_values[0] // 100} INR; authoritative DB catalogue total "
                        f"enforced at ₹{total_paise // 100:,}."
                    ),
                }
            )

    # 5. Unsupported allergen / dietary cross-contact claims
    if ALLERGEN_GUARANTEE_PATTERNS.search(combined):
        flags.append(
            {
                "code": "UNSUPPORTED_ALLERGEN_GUARANTEE",
                "severity": "warn",
                "message": "Unsupported dietary/allergen guarantee detected; owner verification required (never auto-promise zero cross-contact).",
            }
        )

    # 6. Ingredient stock shortage
    if stock_info and any(row.get("shortage", 0) > 0 for row in stock_info.get("ingredients", [])):
        flags.append(
            {
                "code": "STOCK_SHORTAGE",
                "severity": "block",
                "message": "Available unreserved stock is insufficient for this order quantity.",
            }
        )

    # 7. Pickup hour capacity collision
    if capacity_info and capacity_info.get("blocked"):
        flags.append(
            {
                "code": "PICKUP_CAPACITY_EXCEEDED",
                "severity": "block",
                "message": "Hourly IST pickup capacity exceeded; adjust pickup slot before confirming.",
            }
        )

    # 8. Duplicate / Multi-order modification ambiguity
    if turn.duplicate:
        flags.append(
            {
                "code": "DUPLICATE_SUSPECTED",
                "severity": "block",
                "message": "Possible duplicate order in recent history; confirm separate order or merge target.",
            }
        )
    if turn.intent in ("change", "unclear") and not turn.target_id:
        flags.append(
            {
                "code": "AMBIGUOUS_TARGET_ORDER",
                "severity": "block",
                "message": "Multiple orders/unclear target for modification; select the exact target order.",
            }
        )

    meta = get_draft_meta(turn)
    if meta.get("multi_intent") and meta.get("claim_amount_paise"):
        flags.append(
            {
                "code": "MULTI_INTENT_DETECTED",
                "severity": "warn",
                "message": (
                    f"Message also mentions a ₹{meta['claim_amount_paise'] // 100:,} advance/payment claim; "
                    "record and verify that payment claim separately after reviewing this order."
                ),
            }
        )
    if meta.get("no_op"):
        flags.append(
            {
                "code": "CONFIRMED_ORDER_NO_OP",
                "severity": "warn",
                "message": "Proposed values match the existing confirmed order with no actual changes.",
            }
        )
    if turn.intent in ("enquiry", "claim") and not turn.target_id and len(meta.get("claim_candidates") or []) > 1:
        flags.append(
            {
                "code": "MULTIPLE_MATCHING_ORDERS",
                "severity": "warn",
                "message": "Multiple active orders match this conversation; choose the specific order carefully.",
            }
        )

    # 9. Post-prep edit block
    if turn.target_id and turn.intent in ("change", "unclear"):
        target = db.get(Order, turn.target_id)
        if target and target.stage != "confirmed":
            flags.append(
                {
                    "code": "POST_PREP_EDIT_BLOCKED",
                    "severity": "block",
                    "message": f"Order stage is '{target.stage}'; preparation started, item/pickup edits are blocked.",
                }
            )

    _ = (CLARIFY, language_hint)
    return flags
