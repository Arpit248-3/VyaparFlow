"""Authoritative order planning, reservation, fulfilment and replay rules."""

import hmac
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import phonenumbers
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from .db import (
    Capacity,
    Customer,
    Dish,
    Ingredient,
    Inventory,
    Movement,
    Order,
    OrderLine,
    PrepRule,
    ProductionWork,
    Recipe,
    Reservation,
    Shop,
    WeekLimit,
)
from .planner import check_materials, monday, plan_work, work_view

SHOP_TIME = ZoneInfo("Asia/Kolkata")
HORIZON = 7
MAX_STOCK = 10**12
PositiveID = Annotated[int, Field(strict=True, ge=1, le=2147483647)]
Amount = Annotated[int, Field(strict=True, ge=1, le=10**10)]
Label = Annotated[str, Field(min_length=1, max_length=80)]
PHONE_TEXT = re.compile(r"(?:\+?\d[\s().-]*){7,}")


def today():
    return datetime.now(SHOP_TIME).date()


def dates(start):
    return [start + timedelta(days=n) for n in range(HORIZON + 1)]


def check_day(day, start):
    if day not in dates(start):
        raise HTTPException(
            422, "Choose today or one of the next seven dates in India."
        )


def digest(key, purpose, value):
    canonical = json.dumps(
        [purpose, value], ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )
    return hmac.new(key, canonical.encode(), sha256).hexdigest()


def customer_id(key, phone):
    try:
        if not re.fullmatch(r"\+?[0-9() .-]{7,32}", phone):
            raise ValueError
        number = phonenumbers.parse(phone, "IN")
        if not phonenumbers.is_valid_number(number):
            raise ValueError
    except (ValueError, phonenumbers.NumberParseException):
        raise HTTPException(
            422, "Enter a valid phone number. Include +country code outside India."
        ) from None
    return digest(
        key,
        "phone",
        phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164),
    )


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True
    )


class Line(Input):
    dish_id: PositiveID
    quantity: int = Field(strict=True, ge=1, le=999)


class Basket(Input):
    name: Label
    phone: str = Field(min_length=7, max_length=32)
    pickup_date: date
    items: list[Line] = Field(min_length=1, max_length=50)
    notes: str = Field(default="", max_length=350)
    source_id: str = Field(default="", max_length=180)
    request_key: UUID

    @field_validator("name", "notes")
    @classmethod
    def exclude_phone(cls, value):
        if PHONE_TEXT.search(value):
            raise ValueError("Keep phone numbers in the phone field.")
        return value

    @field_validator("items")
    @classmethod
    def distinct(cls, items):
        if len({line.dish_id for line in items}) != len(items):
            raise ValueError("Combine quantities of the same dish.")
        return sorted(items, key=lambda line: line.dish_id)


class Confirmation(Basket):
    quote: str = Field(min_length=64, max_length=64)
    repeat_of: PositiveID | None = None


def schedule(db, start):
    days = dates(start)
    limits = {
        row.pickup_date: row.units
        for row in db.scalars(select(Capacity).where(Capacity.pickup_date.in_(days)))
    }
    default = db.get(Shop, 1).default_capacity
    totals = Counter()
    week_used = Counter()
    weeks = {monday(day) for day in days}
    week_limits = {
        w.week_start: w.units
        for w in db.scalars(select(WeekLimit).where(WeekLimit.week_start.in_(weeks)))
    }
    query = (
        select(ProductionWork.production_date, ProductionWork.units)
        .join(Order)
        .where(
            Order.status != "cancelled",
            ProductionWork.production_date.between(
                min(weeks), max(weeks) + timedelta(days=6)
            ),
        )
    )
    for day, units in db.execute(query):
        totals[day] += units
        week_used[monday(day)] += units
    return [
        {
            "date": day,
            "limit": limits.get(day, default),
            "used": totals[day],
            "free": limits.get(day, default) - totals[day],
            "custom": day in limits,
            "week_start": monday(day),
            "week_limit": week_limits.get(monday(day), 120),
            "week_used": week_used[monday(day)],
            "week_free": week_limits.get(monday(day), 120) - week_used[monday(day)],
        }
        for day in days
    ]


def inventory(db, start):
    # A late unprepared order still holds stock. Calendar rollover cannot release it.
    held = defaultdict(Counter)
    query = (
        select(ProductionWork)
        .join(Order)
        .where(Order.status == "confirmed", ProductionWork.complete.is_(False))
    )
    for task in db.scalars(query):
        for item, amount in task.materials.items():
            held[int(item)][task.production_date] += amount
    items = []
    for stock, name in db.execute(
        select(Inventory, Ingredient.name).join(Ingredient).order_by(Ingredient.name)
    ):
        holds = held[stock.ingredient_id]
        reserved = sum(holds.values())
        items.append(
            {
                "id": stock.ingredient_id,
                "name": name,
                "unit": stock.unit,
                "on_hand": stock.on_hand,
                "held": reserved,
                "free": stock.on_hand - reserved,
                "days": [holds[day] for day in dates(start)],
                "overdue": sum(qty for day, qty in holds.items() if day < start),
            }
        )
    return items


def menu(db):
    rules = {r.dish_id: r for r in db.scalars(select(PrepRule))}
    recipes = defaultdict(list)
    for item in db.scalars(select(Recipe).order_by(Recipe.ingredient_id)):
        rule = rules.get(item.dish_id)
        prep = rule.prep_ingredients.get(str(item.ingredient_id), 0) if rule else 0
        for stage, amount in (("prep", prep), ("finish", item.amount - prep)):
            if amount:
                recipes[item.dish_id].append(
                    {
                        "ingredient_id": item.ingredient_id,
                        "amount": amount,
                        "stage": stage,
                    }
                )
    return [
        {
            "id": dish.id,
            "name": dish.name,
            "price_paise": dish.price_paise,
            "time_units": dish.time_units,
            **{
                field: getattr(rules.get(dish.id), field, 0)
                for field in ("lead_days", "advance_days", "lag_days", "prep_units")
            },
            "recipe": recipes[dish.id],
            "version": dish.version,
        }
        for dish in db.scalars(select(Dish).order_by(Dish.id))
    ]


def order_view(order, lines):
    return {
        "id": order.id,
        "name": order.customer_name,
        "customer_ref": order.customer_id[:10],
        "pickup_date": order.pickup_date,
        "status": order.status,
        "notes": order.notes,
        "repeat_of": order.repeat_of,
        "items": [
            {
                "name": line.dish_name,
                "quantity": line.quantity,
                "dish_id": line.dish_id,
                "price_paise": line.price_paise,
                "time_units": line.time_units,
            }
            for line in lines
        ],
        "total_paise": sum(line.price_paise * line.quantity for line in lines),
        "time_units": sum(line.time_units * line.quantity for line in lines),
    }


def get_order(db, order):
    lines = db.scalars(
        select(OrderLine)
        .where(OrderLine.order_id == order.id)
        .order_by(OrderLine.dish_id)
    )
    return {
        **order_view(order, list(lines)),
        "work": [
            work_view(t)
            for t in db.scalars(
                select(ProductionWork)
                .where(ProductionWork.order_id == order.id)
                .order_by(ProductionWork.production_date)
            )
        ],
    }


def order_list(db, start):
    statement = (
        select(Order)
        .where(
            (Order.pickup_date >= start) | Order.status.in_(["confirmed", "prepared"])
        )
        .order_by(Order.pickup_date, Order.id.desc())
    )
    orders = list(db.scalars(statement))
    lines = defaultdict(list)
    for line in db.scalars(
        select(OrderLine)
        .where(
            OrderLine.order_id.in_(statement.with_only_columns(Order.id).order_by(None))
        )
        .order_by(OrderLine.dish_id)
    ):
        lines[line.order_id].append(line)
    work = defaultdict(list)
    for task in db.scalars(
        select(ProductionWork)
        .where(
            ProductionWork.order_id.in_(
                statement.with_only_columns(Order.id).order_by(None)
            )
        )
        .order_by(ProductionWork.production_date)
    ):
        work[task.order_id].append(work_view(task))
    return [
        {**order_view(order, lines[order.id]), "work": work[order.id]}
        for order in orders
    ]


def checkout(db, key, basket: Basket, start, *, commit=False):
    """Run the same checks for preview and placement, under a write lock for placement."""
    cid = customer_id(key, basket.phone)
    lines = [line.model_dump() for line in basket.items]
    signature = digest(key, "order", [cid, basket.pickup_date.isoformat(), lines])
    source = digest(key, "source", basket.source_id) if basket.source_id else None
    payload = digest(key, "request", [signature, basket.name, basket.notes, source])
    request_key = str(basket.request_key)
    lookup = Order.request_key == request_key
    if source:
        lookup = lookup | (Order.source_digest == source)
    prior = list(db.scalars(select(Order).where(lookup)))
    if prior:
        if len(prior) != 1 or prior[0].request_digest != payload:
            raise HTTPException(
                409,
                "This request or message ID already belongs to a different order. Check Orders.",
            )
        return {"order": get_order(db, prior[0]), "replayed": True}

    check_day(basket.pickup_date, start)
    duplicate = db.scalar(
        select(Order)
        .where(Order.fingerprint == signature, Order.status != "cancelled")
        .order_by(Order.id.desc())
        .limit(1)
    )
    dishes = {dish["id"]: dish for dish in menu(db)}
    required = Counter()
    snapshots = []
    total = units = 0
    for line in basket.items:
        dish = dishes.get(line.dish_id)
        if not dish or not dish["recipe"]:
            raise HTTPException(422, "Choose a dish with a complete recipe.")
        total += line.quantity * dish["price_paise"]
        units += line.quantity * dish["time_units"]
        snapshots.append(
            {
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "quantity": line.quantity,
                "price_paise": dish["price_paise"],
                "time_units": dish["time_units"],
            }
        )
        for row in dish["recipe"]:
            required[row["ingredient_id"]] += row["amount"] * line.quantity
    ingredients = []
    stocks = inventory(db, start)
    for stock in stocks:
        need = required.get(stock["id"])
        if need:
            ingredients.append(
                {
                    "id": stock["id"],
                    "name": stock["name"],
                    "unit": stock["unit"],
                    "required": need,
                    "free": stock["free"],
                    "missing": max(0, need - stock["free"]),
                }
            )
    days = schedule(db, start)
    day = next(slot for slot in days if slot["date"] == basket.pickup_date)
    has_stock = all(row["missing"] == 0 for row in ingredients)

    def candidate(pickup):
        work, reason = plan_work(basket, dishes, pickup, days)
        return work, reason or check_materials(work, stocks, days)

    work, reason = candidate(basket.pickup_date)
    quote = digest(
        key,
        "quote",
        [
            payload,
            snapshots,
            [
                {**task, "production_date": task["production_date"].isoformat()}
                for task in work
            ],
        ],
    )
    customer = db.get(Customer, cid)
    result = {
        "total_paise": total,
        "time_units": units,
        "day": day,
        "ingredients": ingredients,
        "items": snapshots,
        "quote": quote,
        "available": has_stock and not reason,
        "work": work,
        "reason": reason,
        "other_dates": [
            slot["date"]
            for slot in days
            if has_stock
            and slot["date"] != basket.pickup_date
            and not candidate(slot["date"])[1]
        ],
        "duplicate": get_order(db, duplicate) if duplicate else None,
        "customer_ref": cid[:10],
        "known_name": customer.name if customer else None,
    }
    if not commit:
        return result
    if not result["available"]:
        raise HTTPException(
            409,
            {
                "message": "Insufficient stock or preparation time.",
                "plan": jsonable_encoder(result),
            },
        )
    if not hmac.compare_digest(basket.quote.encode(), quote.encode()):
        raise HTTPException(
            409,
            "Order details or the production schedule changed. Review the latest plan.",
        )
    if (duplicate.id if duplicate else None) != basket.repeat_of:
        raise HTTPException(
            409,
            {
                "message": "Check for a matching order before confirming.",
                "plan": jsonable_encoder(result),
            },
        )
    if customer is None:
        db.add(Customer(id=cid, name=basket.name))
        db.flush()
    order = Order(
        customer_id=cid,
        customer_name=basket.name,
        pickup_date=basket.pickup_date,
        status="confirmed",
        notes=basket.notes,
        fingerprint=signature,
        request_key=request_key,
        source_digest=source,
        request_digest=payload,
        repeat_of=basket.repeat_of,
    )
    db.add(order)
    db.flush()
    db.add_all(ProductionWork(order_id=order.id, **task) for task in work)
    db.add_all(OrderLine(order_id=order.id, **line) for line in snapshots)
    db.add_all(
        Reservation(order_id=order.id, ingredient_id=item, amount=amount)
        for item, amount in required.items()
    )
    db.flush()
    return {"order": get_order(db, order), "replayed": False}


def change_stage(
    db,
    order_id,
    action: Literal["prepare", "fulfil", "cancel"],
    production_date=None,
    current_day=None,
):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Order unavailable.")
    target = {"prepare": "prepared", "fulfil": "fulfilled", "cancel": "cancelled"}[
        action
    ]
    if order.status == target:
        return get_order(db, order)
    if (order.status, action) not in {
        ("confirmed", "prepare"),
        ("confirmed", "cancel"),
        ("prepared", "fulfil"),
    }:
        raise HTTPException(409, "This order has already moved on. Refresh Orders.")
    tasks = list(
        db.scalars(select(ProductionWork).where(ProductionWork.order_id == order_id))
    )
    if action == "cancel" and any(t.complete for t in tasks):
        raise HTTPException(409, "Preparation already started.")
    if action == "prepare":
        current_day = current_day or today()
        work_days = {t.production_date for t in tasks}
        if not work_days:
            raise HTTPException(409, "This order has no production schedule.")
        if production_date is None and len(work_days) > 1:
            raise HTTPException(422, "Choose the production date to mark complete.")
        day = production_date or min(work_days)
        if day not in work_days or day > current_day:
            raise HTTPException(409, "Select scheduled work due today or earlier.")
        if any(t.production_date < day and not t.complete for t in tasks):
            raise HTTPException(409, "Complete earlier scheduled work first.")
        for task in tasks:
            if task.production_date != day or task.complete:
                continue
            for item, amount in task.materials.items():
                stock = db.get(Inventory, int(item))
                stock.on_hand -= amount
                db.add(
                    Movement(
                        order_id=order.id,
                        ingredient_id=int(item),
                        amount=-amount,
                        reason="Prepared",
                    )
                )
            task.complete = True
        if not all(t.complete for t in tasks):
            return get_order(db, order)
    order.status = target
    return get_order(db, order)
