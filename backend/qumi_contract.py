"""Strict boundary for AI proposals. Keep the handoff files as the source of truth."""

import json
from copy import deepcopy
from datetime import date
from pathlib import Path

from fastapi import HTTPException
from jsonschema import Draft202012Validator, FormatChecker, validators

HANDOFF = Path(__file__).resolve().parents[1] / "contracts" / "qumi"
SCHEMA = json.loads((HANDOFF / "ai-proposal.schema.json").read_text(encoding="utf8"))
# JSON Schema accepts 1.0 as an integer. Qumi requires integer JSON tokens.
StrictValidator = validators.extend(
    Draft202012Validator,
    type_checker=Draft202012Validator.TYPE_CHECKER.redefine(
        "integer", lambda _, value: type(value) is int
    ),
)
VALIDATOR = StrictValidator(SCHEMA, format_checker=FormatChecker())


def generation_schema():
    # Provider-compatible subset. Validate against the complete schema on return.
    schema = deepcopy(SCHEMA)
    schema.pop("$schema")
    for node in (schema, schema["$defs"]["Suggestion"]):
        node.pop("allOf")
        node["required"] = list(node["properties"])
        for field in node["properties"].values():
            # Keep the provider grammar small. Large numeric ranges and nested
            # array limits exceed Gemini's constrained decoding state budget.
            # The complete unmodified handoff is enforced by VALIDATOR below.
            for option in [field, *field.get("anyOf", [])]:
                for key in ("default", "minimum", "maximum", "maxItems", "maxLength",
                            "minLength", "title", "format"):
                    option.pop(key, None)
    return schema


def owner_summary(value, dishes):
    """Render the AI's structured request so prose cannot contradict the operations."""
    intent = value["intent"]
    target = (
        f"order #{value['order_id']}" if value.get("order_id") else "the selected order"
    )
    if intent == "clarify":
        return (
            f"Clarification needed for {target}. " + value["question"]
            if value.get("order_id")
            else "Clarification needed. " + value["question"]
        )
    if intent == "cancel":
        return f"Request to cancel {target} in full."
    parts = ["New order" if intent == "create" else f"Change {target}"]
    for item in value.get("items", []):
        name = dishes[item["dish_id"]]
        count = item.get("quantity")
        op = item["op"]
        if op == "replace":
            old = dishes[item["replaces_dish_id"]]
            parts.append(
                f"Replace {item.get('replace_quantity') or 'all'} × {old} with {count} × {name}"
            )
        elif op == "remove":
            parts.append(f"Remove all {name}")
        elif op == "set":
            parts.append(
                f"{count} × {name}"
                if intent == "create"
                else f"Set {name} to {count} total"
            )
        else:
            parts.append(f"{op.capitalize()} {count} × {name}")
    if value.get("pickup_date"):
        # ISO dates in free text resemble a phone number to Qumi's privacy filter.
        pickup = date.fromisoformat(value["pickup_date"])
        parts.append(f"Pickup {pickup:%d %B %Y}")
    if value.get("slot_id"):
        parts.append(f"Finishing slot #{value['slot_id']}")
    if value.get("clear_slot"):
        parts.append("Clear slot preference")
    if value.get("notes") is not None:
        parts.append(
            "Notes “" + value["notes"] + "”" if value["notes"] else "Clear notes"
        )
    if len(parts) == 1:
        raise HTTPException(422, "No order changes were specified.")
    if value.get("name"):
        parts.append("Customer " + value["name"])
    result = ". ".join(parts)
    if len(result) > 500:
        return f"{parts[0]}. Review all {len(parts) - 1} details in the full proposal before approval."
    return result


def validate_proposal(value, catalogue):
    if not VALIDATOR.is_valid(value) or any(
        isinstance(v, str) and not v.strip() for k, v in value.items() if k != "notes"
    ):
        raise HTTPException(422, "Invalid Qumi proposal. Review the request and retry.")
    dishes = {dish["dish_id"]: dish["name"] for dish in catalogue["dishes"]}
    seen = set()
    for item in value.get("items", []):
        for key in ("dish_id", "replaces_dish_id"):
            dish = item.get(key)
            if dish is None:
                continue
            if dish not in dishes or dish in seen:
                raise HTTPException(422, "Unknown or overlapping Qumi dishes.")
            seen.add(dish)
    if value.get("slot_id") and not any(
        slot["id"] == value["slot_id"]
        and (
            not value.get("pickup_date")
            or str(slot["production_date"]) == value["pickup_date"]
        )
        for slot in catalogue["slots"]
    ):
        raise HTTPException(422, "Unknown or mismatched Qumi finishing slot.")
    if value["intent"] == "clarify" and (
        value.get("clear_slot")
        or any(value.get(k) is not None for k in ("pickup_date", "slot_id", "notes"))
    ):
        raise HTTPException(422, "Clarification cannot include order edits.")
    return {**value, "summary_en": owner_summary(value, dishes)}
