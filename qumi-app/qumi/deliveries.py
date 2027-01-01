"""Expected supply is a projection. Only receipt changes physical inventory."""

from collections import defaultdict
from datetime import date
from typing import Annotated

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import select

from .db import Inventory, Movement, Shop, StockDelivery, StockDeliveryLine, now
from .orders import MAX_STOCK, Input, Label, PositiveID, projection_problem

Key = Annotated[str, Field(min_length=1, max_length=180)]


class ExpectedLine(Input):
    ingredient_id: PositiveID
    expected_amount: int = Field(strict=True, gt=0, le=MAX_STOCK)


class DeliveryInput(Input):
    supplier_name: Label
    expected_date: date
    request_key: Key
    lines: list[ExpectedLine] = Field(min_length=1, max_length=500)


class ReceivedLine(Input):
    ingredient_id: PositiveID
    received_amount: int | None = Field(default=None, strict=True, ge=0, le=MAX_STOCK)


class ReceiptInput(Input):
    receipt_key: Key
    lines: list[ReceivedLine] = Field(default_factory=list, max_length=500)


def delivery_view(delivery, lines):
    return {
        "id": delivery.id,
        "supplier_name": delivery.supplier_name,
        "expected_date": delivery.expected_date,
        "status": delivery.status,
        "created_at": delivery.created_at,
        "received_at": delivery.received_at,
        "lines": [
            {
                "ingredient_id": row.ingredient_id,
                "expected_amount": row.expected_amount,
                "received_amount": row.received_amount,
            }
            for row in lines
        ],
    }


def deliveries(db):
    lines = defaultdict(list)
    for row in db.scalars(
        select(StockDeliveryLine).order_by(StockDeliveryLine.ingredient_id)
    ):
        lines[row.delivery_id].append(row)
    return [
        delivery_view(d, lines[d.id])
        for d in db.scalars(
            select(StockDelivery).order_by(
                StockDelivery.expected_date, StockDelivery.id
            )
        )
    ]


def delivery_lines(db, delivery_id):
    return list(
        db.scalars(
            select(StockDeliveryLine)
            .where(StockDeliveryLine.delivery_id == delivery_id)
            .order_by(StockDeliveryLine.ingredient_id)
        )
    )


def schedule_delivery(db, data, start):
    expected = {line.ingredient_id: line.expected_amount for line in data.lines}
    if len(expected) != len(data.lines):
        raise HTTPException(422, "Combine duplicate ingredients.")
    prior = db.scalar(
        select(StockDelivery).where(StockDelivery.request_key == data.request_key)
    )
    if prior:
        lines = delivery_lines(db, prior.id)
        if (
            prior.supplier_name != data.supplier_name
            or prior.expected_date != data.expected_date
            or expected != {line.ingredient_id: line.expected_amount for line in lines}
        ):
            raise HTTPException(409, "Delivery request changed.")
        return {**delivery_view(prior, lines), "replayed": True}
    if data.expected_date < start:
        raise HTTPException(422, "Choose today or a future delivery date.")
    existing = set(
        db.scalars(
            select(Inventory.ingredient_id).where(Inventory.ingredient_id.in_(expected))
        )
    )
    if expected.keys() != existing:
        raise HTTPException(422, "Unknown inventory ingredient.")
    delivery = StockDelivery(status="scheduled", **data.model_dump(exclude={"lines"}))
    db.add(delivery)
    db.flush()
    lines = [
        StockDeliveryLine(delivery_id=delivery.id, **line.model_dump())
        for line in data.lines
    ]
    db.add_all(lines)
    return {**delivery_view(delivery, lines), "replayed": False}


def receive_delivery(db, delivery_id, data, start):
    delivery = db.get(StockDelivery, delivery_id)
    if not delivery:
        raise HTTPException(404, "Delivery unavailable.")
    lines = delivery_lines(db, delivery_id)
    actual = {line.ingredient_id: line.received_amount for line in data.lines}
    if len(actual) != len(data.lines) or not actual.keys() <= {
        line.ingredient_id for line in lines
    }:
        raise HTTPException(422, "Choose each scheduled ingredient at most once.")
    for line in lines:
        if actual.get(line.ingredient_id) is None:
            actual[line.ingredient_id] = line.expected_amount
    previous = db.scalar(
        select(StockDelivery).where(StockDelivery.receipt_key == data.receipt_key)
    )
    if previous:
        if delivery != previous or any(
            actual[line.ingredient_id] != line.received_amount for line in lines
        ):
            raise HTTPException(409, "Receipt request changed.")
        return {**delivery_view(delivery, lines), "replayed": True}
    if delivery.status != "scheduled":
        raise HTTPException(409, "Only scheduled deliveries can be received.")
    delivery.status = "received"
    delivery.receipt_key = data.receipt_key
    delivery.received_at = now()
    for line in lines:
        item = line.ingredient_id
        amount = line.received_amount = actual[item]
        if not amount:
            continue  # Preserve a zero receipt on the line. Movements must be nonzero.
        stock = db.get(Inventory, item)
        if stock.on_hand + amount > MAX_STOCK:
            raise HTTPException(409, "Receipt exceeds the physical stock limit.")
        stock.on_hand += amount
        db.add(
            Movement(
                ingredient_id=item,
                amount=amount,
                reason=f"Delivery #{delivery_id}",
                request_key=f"{data.receipt_key}:{item}",
            )
        )
    # Record the real count even if the supplier fell short. Keep all holds.
    return {
        **delivery_view(delivery, lines),
        "replayed": False,
        "shortfall": projection_problem(db, start),
    }


def cancel_delivery(db, delivery_id, start):
    delivery = db.get(StockDelivery, delivery_id)
    if not delivery:
        raise HTTPException(404, "Delivery unavailable.")
    if delivery.status != "scheduled":
        raise HTTPException(409, "Only scheduled deliveries can be cancelled.")
    delivery.status = "cancelled"
    if db.get(Shop, 1).allow_expected_deliveries and delivery.expected_date >= start:
        problem = projection_problem(
            db, start, {line.ingredient_id for line in delivery_lines(db, delivery.id)}
        )
        if problem:
            raise HTTPException(409, problem)
    return delivery_view(delivery, delivery_lines(db, delivery_id))
