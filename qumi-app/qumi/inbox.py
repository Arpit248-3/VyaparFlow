"""Untrusted message suggestions. Only owner approval changes a booking."""

import re
from datetime import date
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, ValidationError, field_validator, model_validator
from sqlalchemy import select

from .db import Dish, InboxMessage, Order, OrderChange
from .orders import (
    PHONE_TEXT,
    Input,
    Label,
    PositiveID,
    customer_id,
    digest,
    editable_order,
    get_order,
)


class Suggestion(Input):
    op: Literal["set", "add", "subtract", "remove", "replace"] = "set"
    dish_id: PositiveID | None
    quantity: int | None = Field(default=None, strict=True, ge=0, le=999)
    replaces_dish_id: PositiveID | None = None
    replace_quantity: int | None = Field(default=None, strict=True, ge=1, le=999)

    @model_validator(mode="before")
    @classmethod
    def legacy_operations(cls, data):
        # Accept the original absolute quantities and full substitutions.
        if isinstance(data, dict) and "op" not in data:
            if data.get("replaces_dish_id") is not None:
                return {**data, "op": "replace"}
            if type(data.get("quantity")) is int and data["quantity"] == 0:
                return {**data, "op": "remove", "quantity": None}
        return data


class Proposal(Input):
    intent: Literal["create", "change", "cancel", "clarify"]
    summary_en: str = Field(min_length=1, max_length=500)
    name: Label | None = None
    order_id: PositiveID | None = None
    pickup_date: date | None = None
    slot_id: PositiveID | None = None
    clear_slot: bool = Field(default=False, strict=True)
    items: list[Suggestion] = Field(default_factory=list, max_length=50)
    notes: str | None = Field(default=None, max_length=350)
    question: str | None = Field(default=None, min_length=1, max_length=250)

    @field_validator("pickup_date", mode="before")
    @classmethod
    def iso_date(cls, value):
        if value is not None and (
            not isinstance(value, str)
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
        ):
            raise ValueError("Use a calendar date in YYYY-MM-DD format.")
        return value

    @field_validator("name", "summary_en", "notes", "question")
    @classmethod
    def redact_phone(cls, value):
        if value and PHONE_TEXT.search(value):
            raise ValueError("Keep phone numbers out of the suggestion.")
        return value

    @model_validator(mode="after")
    def coherent(self):
        if self.intent == "clarify":
            if not self.question:
                raise ValueError("Supply a clarification question.")
            return self
        if self.question:
            raise ValueError("Use clarify for unresolved questions.")
        if self.intent == "cancel" and (
            self.items
            or self.pickup_date
            or self.slot_id
            or self.clear_slot
            or self.notes is not None
        ):
            raise ValueError("Send cancellation separately from changes.")
        if self.intent == "create" and (
            self.order_id or self.clear_slot or not self.items
        ):
            raise ValueError(
                "New orders require items and cannot reference an existing order."
            )
        if self.clear_slot and self.slot_id:
            raise ValueError("Choose a slot or clear the preference.")
        touched = set()
        for item in self.items:
            if item.dish_id is None:
                raise ValueError("Use clarify for unknown dishes.")
            if self.intent == "create" and item.op not in ("set", "add"):
                raise ValueError("New orders can only add items.")
            if item.op == "remove":
                if item.quantity is not None:
                    raise ValueError(
                        "Remove deletes the entire line. Use subtract for partial removal."
                    )
            elif not item.quantity:
                raise ValueError("Specify a positive whole quantity.")
            if item.op == "replace":
                if not item.replaces_dish_id or item.replaces_dish_id == item.dish_id:
                    raise ValueError("Replacement needs two distinct dishes.")
            elif item.replaces_dish_id or item.replace_quantity:
                raise ValueError("Only replacements may specify an old dish.")
            affected = {item.dish_id}
            if item.replaces_dish_id:
                affected.add(item.replaces_dish_id)
            if touched & affected:
                raise ValueError("Supply one operation per affected dish.")
            touched.update(affected)
        self.items.sort(key=lambda item: item.dish_id)
        return self


class DraftTarget(Input):
    order_id: PositiveID | None = None
    revision: PositiveID | None = None


def apply_items(items, existing):
    quantities = {line["dish_id"]: line["quantity"] for line in existing}
    for item in items:
        dish = item.dish_id
        if item.op in ("subtract", "remove", "replace"):
            source = item.replaces_dish_id or dish
            current = quantities.get(source, 0)
            remove = (
                item.quantity
                if item.op == "subtract"
                else item.replace_quantity or current
            )
            if not current or remove > current:
                raise HTTPException(
                    409, f"Check the booked quantity for dish #{source}."
                )
            if remove == current:
                del quantities[source]
            else:
                quantities[source] -= remove
            if item.op != "replace":
                continue
        if item.op == "set":
            quantities[dish] = item.quantity
        else:
            quantities[dish] = quantities.get(dish, 0) + item.quantity
    if not quantities:
        raise HTTPException(409, "Removing every item requires explicit cancellation.")
    if len(quantities) > 50 or max(quantities.values()) > 999:
        raise HTTPException(422, "Too many dishes or units.")
    return [
        {"dish_id": dish, "quantity": qty} for dish, qty in sorted(quantities.items())
    ]


def reviewed_draft(db, inbox_id, target):
    message = db.get(InboxMessage, inbox_id)
    if not message or message.dismissed:
        raise HTTPException(404, "Message unavailable.")
    if message.order_id:
        raise HTTPException(409, "Message already handled.")
    try:
        proposal = Proposal.model_validate(message.proposal)
    except ValidationError:
        raise HTTPException(422, "Review this older suggestion manually.") from None
    if proposal.intent == "clarify":
        raise HTTPException(409, proposal.question)
    order = {}
    if proposal.intent in ("change", "cancel"):
        if not target.order_id or not target.revision:
            raise HTTPException(422, "Select an order and its revision.")
        if proposal.order_id and target.order_id != proposal.order_id:
            raise HTTPException(
                409, "The selected order differs from the request. Review manually."
            )
        _, order = editable_order(
            db, target.order_id, message.customer_id, target.revision
        )
    elif target.order_id or target.revision:
        raise HTTPException(422, "A new order cannot reference an existing order.")
    if proposal.intent == "cancel":
        return {"action": "cancel", "inbox_id": inbox_id, "revision": target.revision}
    items = apply_items(proposal.items, order.get("items", []))
    known = set(db.scalars(select(Dish.id)))
    if any(line["dish_id"] not in known for line in items):
        raise HTTPException(422, "Check the catalogue for unknown dishes.")
    day = proposal.pickup_date or order.get("pickup_date")
    slot = proposal.slot_id
    if not slot and not proposal.clear_slot and day == order.get("pickup_date"):
        slot = next((t["slot_id"] for t in order.get("work", []) if t["slot_id"]), None)
    draft = {
        "inbox_id": inbox_id,
        "items": items,
        "pickup_date": day,
        "slot_id": slot,
        "name": proposal.name or order.get("name"),
        "notes": order.get("notes", "") if proposal.notes is None else proposal.notes,
    }
    if order:
        draft["revision"] = target.revision
    return draft


class ReviewedSource(Input):
    phone: str = Field(min_length=7, max_length=32)
    source_id: str = Field(min_length=1, max_length=180)
    review_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


def replay_review(db, key, data):
    source = digest(key, "source", data.source_id)
    cid = customer_id(key, data.phone)
    row = db.scalar(select(InboxMessage).where(InboxMessage.source_digest == source))
    if not row:
        return None
    if row.customer_id != cid or row.review_digest != digest(
        key, "review", data.review_digest
    ):
        raise HTTPException(
            409, "Message already submitted with different reviewed details."
        )
    return {"inbox_id": row.id, "replayed": True}


class Incoming(Input):
    review_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    phone: str = Field(min_length=7, max_length=32)
    source_id: str = Field(min_length=1, max_length=180)
    proposal: Proposal


class Lookup(Input):
    phone: str | None = Field(default=None, min_length=7, max_length=32)
    inbox_id: PositiveID | None = None
    order_id: PositiveID | None = None


def submit(db, key, data):
    source = digest(key, "source", data.source_id)
    cid = customer_id(key, data.phone)
    if data.review_digest and (previous := replay_review(db, key, data)):
        return previous
    proposal = data.proposal.model_dump(mode="json")
    existing = db.scalar(
        select(InboxMessage).where(InboxMessage.source_digest == source)
    )
    if existing:
        try:
            saved = Proposal.model_validate(existing.proposal).model_dump(mode="json")
        except ValidationError:
            saved = existing.proposal
        if existing.review_digest or existing.customer_id != cid or saved != proposal:
            raise HTTPException(409, "Message ID already used with different details.")
        return {"inbox_id": existing.id, "replayed": True}
    for model in (Order, OrderChange):
        if db.scalar(select(model.id).where(model.source_digest == source)):
            raise HTTPException(409, "Message already processed.")
    row = InboxMessage(
        source_digest=source,
        customer_id=cid,
        proposal=proposal,
        review_digest=digest(key, "review", data.review_digest)
        if data.review_digest
        else None,
    )
    db.add(row)
    db.flush()
    return {"inbox_id": row.id, "replayed": False}


def pending(db):
    return [
        {
            "id": row.id,
            "customer_ref": row.customer_id[:10],
            "proposal": row.proposal,
            "created_at": row.created_at,
        }
        for row in db.scalars(
            select(InboxMessage)
            .where(InboxMessage.order_id.is_(None), InboxMessage.dismissed.is_(False))
            .order_by(InboxMessage.id)
        )
    ]


def matches(db, cid, order_id):
    query = select(Order).where(Order.customer_id == cid)
    if order_id is not None:
        query = query.where(Order.id == order_id)
    else:
        query = query.where(Order.status.in_(("confirmed", "prepared")))
    orders = [get_order(db, row) for row in db.scalars(query.order_by(Order.id.desc()))]
    if order_id is not None and not orders:
        raise HTTPException(404, "Order unavailable for this customer.")
    return {"customer_ref": cid[:10], "orders": orders}
