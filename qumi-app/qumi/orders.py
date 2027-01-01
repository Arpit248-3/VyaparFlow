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
from sqlalchemy import delete, select

from .db import (
    Capacity,
    CapacitySlot,
    Customer,
    Dish,
    InboxMessage,
    Ingredient,
    Inventory,
    Movement,
    Order,
    OrderChange,
    OrderLine,
    Payment,
    PrepRule,
    ProductionWork,
    Recipe,
    Refund,
    Reservation,
    Shop,
    StockDelivery,
    StockDeliveryLine,
    WeekLimit,
)
from .planner import check_materials, material_balances, monday, plan_work, work_view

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
    phone: str | None = Field(default=None, min_length=7, max_length=32)
    inbox_id: PositiveID | None = None
    pickup_date: date
    items: list[Line] = Field(min_length=1, max_length=50)
    notes: str = Field(default="", max_length=350)
    source_id: str = Field(default="", max_length=180)
    request_key: UUID
    slot_id: PositiveID | None = None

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


class Amendment(Basket):
    revision: PositiveID


class ApprovedAmendment(Amendment):
    quote: str = Field(pattern=r"^[0-9a-f]{64}$")
    repeat_of: PositiveID | None = None


def schedule(db, start, exclude=None):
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
            ProductionWork.order_id != exclude,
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


def inventory(db, start, exclude=None):
    # A late unprepared order still holds stock. Calendar rollover cannot release it.
    held = defaultdict(Counter)
    query = (
        select(ProductionWork)
        .join(Order)
        .where(
            Order.status == "confirmed",
            ProductionWork.complete.is_(False),
            ProductionWork.order_id != exclude,
        )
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


def incoming_by_day(db, start):
    incoming = Counter()
    if db.get(Shop, 1).allow_expected_deliveries:
        for day, item, amount in db.execute(
            select(
                StockDelivery.expected_date,
                StockDeliveryLine.ingredient_id,
                StockDeliveryLine.expected_amount,
            )
            .join(StockDeliveryLine)
            .where(
                StockDelivery.status == "scheduled",
                StockDelivery.expected_date.between(
                    start, start + timedelta(days=HORIZON)
                ),
            )
        ):
            incoming[day, item] += amount
    return incoming


def projection_problem(db, start, items=None):
    stocks = inventory(db, start)
    if items is not None:
        stocks = [row for row in stocks if row["id"] in items]
    return check_materials(
        [], stocks, [{"date": day} for day in dates(start)], incoming_by_day(db, start)
    )


def capacity_slots(db, start, exclude=None):
    used = Counter()
    for slot_id, units in db.execute(
        select(ProductionWork.slot_id, ProductionWork.units)
        .join(Order)
        .where(
            ProductionWork.slot_id.is_not(None),
            ProductionWork.order_id != exclude,
            Order.status != "cancelled",
            ProductionWork.production_date.in_(dates(start)),
        )
    ):
        used[slot_id] += units
    return [
        {
            "id": slot.id,
            "production_date": slot.production_date,
            "start_hour": slot.start_hour,
            "end_hour": slot.end_hour,
            "units": slot.units,
            "used": used[slot.id],
            "free": slot.units - used[slot.id],
        }
        for slot in db.scalars(
            select(CapacitySlot)
            .where(CapacitySlot.production_date.in_(dates(start)))
            .order_by(CapacitySlot.production_date, CapacitySlot.start_hour)
        )
    ]


def slot_totals(db, start):
    totals = Counter()
    for slot in capacity_slots(db, start):
        totals[slot["production_date"]] += slot["units"]
    return totals


def save_slot(db, start, data):
    day = data.production_date
    check_day(day, start)
    if data.end_hour <= data.start_hour:
        raise HTTPException(422, "End hour must follow start hour.")
    limit = next(row["limit"] for row in schedule(db, start) if row["date"] == day)
    total = data.units
    record = None
    for slot in capacity_slots(db, start):
        if slot["production_date"] != day:
            continue
        if (slot["start_hour"], slot["end_hour"]) == (data.start_hour, data.end_hour):
            if data.units < slot["used"]:
                raise HTTPException(409, "Slot already has more booked work.")
            record = db.get(CapacitySlot, slot["id"])
        else:
            if (
                data.start_hour < slot["end_hour"]
                and data.end_hour > slot["start_hour"]
            ):
                raise HTTPException(409, "Finishing slots cannot overlap.")
            total += slot["units"]
    if total > limit:
        raise HTTPException(409, "Slots exceed the daily capacity.")
    if record:
        record.units = data.units
    else:
        record = CapacitySlot(**data.model_dump())
        db.add(record)
    db.flush()
    return {"id": record.id, **data.model_dump()}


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


def payment_summaries(db, order_ids):
    # Aggregate independently so several refunds cannot multiply a payment.
    refunded = Counter()
    reserved = Counter()
    pending_refunds = Counter()
    for row in db.scalars(select(Refund).where(Refund.order_id.in_(order_ids))):
        if row.status == "processed":
            refunded[row.order_id] += row.amount_paise
        if row.status == "pending":
            pending_refunds[row.order_id] += row.amount_paise
        if row.status != "failed":
            reserved[row.payment_id] += row.amount_paise
    payments = defaultdict(list)
    for row in db.scalars(
        select(Payment).where(Payment.order_id.in_(order_ids)).order_by(Payment.id)
    ):
        payments[row.order_id].append(
            {
                "id": row.id,
                "provider": row.provider,
                "status": row.status,
                "amount_paise": row.amount_paise,
                "refundable_paise": row.amount_paise - reserved[row.id]
                if row.status == "captured"
                else 0,
            }
        )
    return payments, refunded, pending_refunds


def settlement(total, paid, refunded, pending, pending_refund):
    difference = total - paid + refunded
    return {
        "balance_due_paise": max(0, difference),
        "collect_paise": max(0, difference - pending),
        "refund_due_paise": max(0, -difference - pending_refund),
    }


def order_view(order, lines, summaries):
    payments, refunded, pending_refunds = summaries
    transactions = payments[order.id]
    total = sum(line.subtotal for line in lines)
    paid = sum(p["amount_paise"] for p in transactions if p["status"] == "captured")
    pending = sum(p["amount_paise"] for p in transactions if p["status"] == "pending")
    return {
        "id": order.id,
        "revision": order.revision,
        "name": order.customer_name,
        "customer_ref": order.customer_id[:10],
        "pickup_date": order.pickup_date,
        "status": order.status,
        "notes": order.notes,
        "repeat_of": order.repeat_of,
        "items": [
            {
                "name": line.dish_name,
                "batches": breakdown(line.amounts()),
                "subtotal_paise": line.subtotal,
                "quantity": line.quantity,
                "dish_id": line.dish_id,
                "price_paise": line.price_paise,
                "time_units": line.time_units,
            }
            for line in lines
        ],
        "total_paise": total,
        "payments": transactions,
        "paid_paise": paid,
        "pending_paise": pending,
        "refunded_paise": refunded[order.id],
        "pending_refund_paise": pending_refunds[order.id],
        **settlement(
            0 if order.status == "cancelled" else total,
            paid,
            refunded[order.id],
            pending,
            pending_refunds[order.id],
        ),
        "time_units": sum(line.workload for line in lines),
    }


def get_order(db, order):
    lines = db.scalars(
        select(OrderLine)
        .where(OrderLine.order_id == order.id)
        .order_by(OrderLine.dish_id)
    )
    return {
        **order_view(order, list(lines), payment_summaries(db, [order.id])),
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
    summaries = payment_summaries(
        db, statement.with_only_columns(Order.id).order_by(None)
    )
    return [
        {**order_view(order, lines[order.id], summaries), "work": work[order.id]}
        for order in orders
    ]


def identify(db, key, phone, inbox_id=None):
    cid = customer_id(key, phone) if phone else None
    message = None
    if inbox_id:
        message = db.get(InboxMessage, inbox_id)
        if not message or message.dismissed or (cid and cid != message.customer_id):
            raise HTTPException(404, "Message unavailable for this customer.")
        cid = message.customer_id
    if not cid:
        raise HTTPException(
            422, "Enter the customer's phone number or select a message."
        )
    return cid, message


def editable_order(db, order_id, cid, revision):
    order = db.get(Order, order_id)
    if not order or order.customer_id != cid:
        raise HTTPException(404, "Order unavailable for this customer.")
    view = get_order(db, order)
    label = f"Order #{order_id} · {order.customer_name} · {cid[:10]}"
    if order.status != "confirmed" or any(t["complete"] for t in view["work"]):
        raise HTTPException(
            409, f"{label} cannot be changed or cancelled now. Place a new order."
        )
    if order.revision != revision:
        raise HTTPException(409, f"{label} changed. Reload before reviewing.")
    return order, view


def legacy_batch(line, tasks, current, pickup):
    """Old orders have frozen production totals but no per-unit breakdown."""
    recipe = []
    batch = dict(
        current,
        quantity=line.quantity,
        name=line.dish_name,
        version=None,
        price_paise=line.price_paise,
        time_units=line.time_units,
        prep_units=0,
    )
    for task in tasks:
        if task.units % line.quantity:
            raise HTTPException(409, "Cannot split the original workload safely.")
        if task.stage == "prep":
            gap = (pickup - task.production_date).days
            batch.update(
                prep_units=task.units // line.quantity,
                prep_date=task.production_date.isoformat(),
                lag_days=gap,
                advance_days=gap,
            )
        for ingredient, amount in task.materials.items():
            if amount % line.quantity:
                raise HTTPException(
                    409, "Cannot split the original ingredient totals safely."
                )
            recipe.append(
                {
                    "ingredient_id": int(ingredient),
                    "amount": amount // line.quantity,
                    "stage": task.stage,
                }
            )
    if not recipe:
        raise HTTPException(
            409, "This legacy order lacks per-dish ingredient quantities."
        )
    batch["recipe"] = recipe
    return batch


def booked_batches(db, order, basket, dishes):
    requested = {line.dish_id for line in basket.items}
    lines = list(db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)))
    if any(line.batches is None and line.dish_id in requested for line in lines):
        tasks = defaultdict(list)
        for task in db.scalars(
            select(ProductionWork).where(ProductionWork.order_id == order.id)
        ):
            tasks[task.dish_id].append(task)
        # Very old backfills put all materials on the first line. Never guess the split.
        if any(not any(t.materials for t in tasks[line.dish_id]) for line in lines):
            raise HTTPException(
                409, "This legacy order lacks per-dish ingredient quantities."
            )
    result = {}
    for line in lines:
        if line.dish_id in requested:
            result[line.dish_id] = line.batches or [
                legacy_batch(
                    line, tasks[line.dish_id], dishes[line.dish_id], order.pickup_date
                )
            ]
    return result


def allocate_batches(line, booked, current):
    remaining = line.quantity
    batches = []
    for original in booked:
        keep = min(remaining, original["quantity"])
        batches.append(dict(original, quantity=keep))
        remaining -= keep
        if not remaining:
            break
    if remaining:
        if not current or not current["recipe"]:
            raise HTTPException(422, "Choose a dish with a complete recipe.")
        batches.append(dict(current, quantity=remaining))
    return batches


def breakdown(batches):
    keys = ("name", "quantity", "price_paise", "time_units", "version")
    return [{key: b.get(key) for key in keys} for b in batches]


def check_replay(db, model, request_key, source, payload):
    lookup = model.request_key == request_key
    if source:
        lookup = lookup | (model.source_digest == source)
    matches = list(db.scalars(select(model).where(lookup)))
    if not matches:
        return None
    if len(matches) != 1 or matches[0].request_digest != payload:
        raise HTTPException(
            409, "Request or message ID already used for different order details."
        )
    return matches[0]


def checkout(db, key, basket: Basket, start, *, commit=False, order_id=None):
    cid, message = identify(db, key, basket.phone, basket.inbox_id)
    if message and basket.source_id:
        raise HTTPException(422, "The inbox already identifies the original message.")
    lines = [line.model_dump() for line in basket.items]
    signature = digest(key, "order", [cid, basket.pickup_date.isoformat(), lines])
    source = digest(key, "source", basket.source_id) if basket.source_id else None
    if message:
        source = message.source_digest
    elif source and db.scalar(
        select(InboxMessage.id).where(InboxMessage.source_digest == source)
    ):
        raise HTTPException(409, "Open this message in the inbox.")
    request_data = [signature, basket.name, basket.notes, source]
    if basket.slot_id is not None:
        request_data.append(basket.slot_id)
    if order_id is not None:
        request_data.extend([order_id, basket.revision])
    payload = digest(key, "amend" if order_id is not None else "request", request_data)
    request_key = str(basket.request_key)
    original = check_replay(db, Order, request_key, source, payload)
    amendment = check_replay(db, OrderChange, request_key, source, payload)
    if original or amendment:
        saved = original or db.get(Order, amendment.order_id)
        return {"order": get_order(db, saved), "replayed": True}
    if message and message.order_id:
        raise HTTPException(409, "This message has already been handled.")
    previous = None
    if order_id is not None:
        order, previous = editable_order(db, order_id, cid, basket.revision)
        if previous["pending_paise"] or previous["pending_refund_paise"]:
            raise HTTPException(
                409,
                "Wait for the pending payment or refund before changing this order.",
            )

    check_day(basket.pickup_date, start)
    duplicate = db.scalar(
        select(Order)
        .where(
            Order.fingerprint == signature,
            Order.status != "cancelled",
            Order.id != order_id,
        )
        .order_by(Order.id.desc())
        .limit(1)
    )
    dishes = {dish["id"]: dish for dish in menu(db)}
    booked = booked_batches(db, order, basket, dishes) if previous else {}
    required = Counter()
    snapshots = []
    offers = []
    total = units = 0
    for line in basket.items:
        current = dishes.get(line.dish_id)
        batches = allocate_batches(line, booked.get(line.dish_id, []), current)
        first = batches[0]
        snapshots.append(
            {
                "dish_id": line.dish_id,
                "dish_name": first["name"],
                "quantity": line.quantity,
                "price_paise": first["price_paise"],
                "time_units": first["time_units"],
                "batches": batches,
            }
        )
        for index, batch in enumerate(batches):
            retained = index < len(booked.get(line.dish_id, []))
            offers.append(
                (
                    batch,
                    order.pickup_date if retained and previous else None,
                    current["lead_days"],
                )
            )
            total += batch["quantity"] * batch["price_paise"]
            units += batch["quantity"] * batch["time_units"]
            for row in batch["recipe"]:
                required[row["ingredient_id"]] += row["amount"] * batch["quantity"]
    stocks = [row for row in inventory(db, start, order_id) if row["id"] in required]
    days = schedule(db, start, order_id)
    slots = capacity_slots(db, start, order_id)
    incoming = incoming_by_day(db, start)
    day = next(slot for slot in days if slot["date"] == basket.pickup_date)

    def validate(work):
        return check_materials(work, stocks, days, incoming)

    def candidate(pickup):
        work, reason = plan_work(basket, offers, pickup, days, slots)
        if reason:
            return work, reason
        shortage = validate(work)
        if shortage and incoming and any(t["stage"] == "prep" for t in work):
            # A different batch may need the last prep day to wait for a shipment.
            # Keep the original dated plan for a meaningful shortage if none fit.
            alternate, problem = plan_work(
                basket, offers, pickup, days, slots, validate
            )
            if not problem:
                return alternate, None
        return work, shortage

    work, reason = candidate(basket.pickup_date)
    for task in work:
        batch = offers[task.pop("batch_index")][0]
        if task["stage"] == "prep":
            batch["prep_date"] = task["production_date"].isoformat()
    missing = Counter()
    remaining = {}
    for stock, _, balance in material_balances(work, stocks, days, incoming):
        item = stock["id"]
        missing[item] = max(missing[item], -balance)
        remaining[item] = balance
    ingredients = []
    for stock in stocks:
        item = stock["id"]
        need = required[item]
        available = remaining[item] + (need if work else 0)
        ingredients.append(
            {
                "id": item,
                "name": stock["name"],
                "unit": stock["unit"],
                "required": need,
                "free": available,
                "missing": max(missing[item], need - available),
            }
        )
    has_stock = all(row["missing"] == 0 for row in ingredients)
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
    if previous:
        quote = digest(
            key,
            "change-quote",
            [quote, previous["paid_paise"], previous["refunded_paise"]],
        )
    customer = db.get(Customer, cid)
    result = {
        "total_paise": total,
        "time_units": units,
        "day": day,
        "ingredients": ingredients,
        "items": [{**row, "batches": breakdown(row["batches"])} for row in snapshots],
        "quote": quote,
        "available": has_stock and not reason,
        "work": work,
        "reason": reason,
        "other_dates": [
            slot["date"]
            for slot in days
            if (has_stock or incoming)
            and slot["date"] != basket.pickup_date
            and not candidate(slot["date"])[1]
        ],
        "duplicate": get_order(db, duplicate) if duplicate else None,
        "customer_ref": cid[:10],
        "known_name": customer.name if customer else None,
    }
    if previous:
        labels = ", ".join(
            f"{row['quantity']} x {row['dish_name']}" for row in snapshots
        )
        label = f"Order #{order_id} · {basket.name} · {cid[:10]} · {labels}"
        result.update(
            order_id=order_id,
            previous_total_paise=previous["total_paise"],
            price_change_paise=total - previous["total_paise"],
            **settlement(
                total, previous["paid_paise"], previous["refunded_paise"], 0, 0
            ),
        )
        if reason:
            result["reason"] = f"{label}. Cannot change order. {reason}"
    if not commit:
        return result
    if not result["available"]:
        raise HTTPException(
            409,
            {
                "message": result["reason"]
                or "Insufficient stock or preparation time.",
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
    if previous:
        db.add(
            OrderChange(
                order_id=order.id,
                revision=order.revision,
                request_key=request_key,
                request_digest=payload,
                source_digest=source,
                previous=jsonable_encoder(previous),
            )
        )
        for model in (ProductionWork, Reservation, OrderLine):
            db.execute(delete(model).where(model.order_id == order.id))
        order.revision += 1
    else:
        order = Order(
            customer_id=cid,
            status="confirmed",
            request_key=request_key,
            source_digest=source,
            request_digest=payload,
            repeat_of=basket.repeat_of,
        )
        db.add(order)
    order.customer_name = basket.name
    order.pickup_date = basket.pickup_date
    order.notes = basket.notes
    order.fingerprint = signature
    db.flush()
    if message:
        message.order_id = order.id
    for task in work:
        fields = {k: v for k, v in task.items() if k not in ("start_hour", "end_hour")}
        db.add(ProductionWork(order_id=order.id, **fields))
    db.add_all(OrderLine(order_id=order.id, **line) for line in snapshots)
    db.add_all(
        Reservation(order_id=order.id, ingredient_id=item, amount=amount)
        for item, amount in required.items()
    )
    db.flush()
    saved = get_order(db, order)
    response = {"order": saved, "replayed": False}
    if previous:
        response["alert"] = (
            f"{label} updated. Total {total} paise. Collect {saved['collect_paise']} paise. Refund {saved['refund_due_paise']} paise."
        )
    return response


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
        summary = get_order(db, order)
        if summary["refund_due_paise"] or summary["pending_refund_paise"]:
            raise HTTPException(
                409, "Settle the outstanding refund before starting production."
            )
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
                if stock.on_hand < amount:
                    raise HTTPException(
                        409,
                        f"Insufficient physical stock. Receive {db.get(Ingredient, int(item)).name} before preparing.",
                    )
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
