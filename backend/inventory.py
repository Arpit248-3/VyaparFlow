"""Ingredient quantities and stock transitions. The caller owns the transaction."""

from collections import Counter
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.finance import slot_units
from backend.models import (
    Action,
    Ingredient,
    Order,
    Product,
    Recipe,
    Reservation,
    Workspace,
)

OPENING = {"flour": ("g", 50000), "cocoa": ("g", 20000), "liners": ("pieces", 4)}
RECIPES = {
    "cake-1": {"flour": 300, "cocoa": 60},
    "cake-15": {"flour": 450, "cocoa": 90},
    "cupcake": {"flour": 35, "cocoa": 8, "liners": 1},
    "brownie": {"flour": 30, "cocoa": 15},
    "vanilla": {"flour": 300},
    "pineapple": {"flour": 310},
    "strawberry": {"flour": 320},
    "forest": {"flour": 280, "cocoa": 90},
    "velvet": {"flour": 300, "cocoa": 20},
    "coffee": {"flour": 300, "cocoa": 15},
    "belgian": {"flour": 280, "cocoa": 110},
    "blueberry": {"flour": 300},
    "butterscotch": {"flour": 310},
    "vanilla-cup": {"flour": 35, "liners": 1},
    "velvet-cup": {"flour": 35, "cocoa": 4, "liners": 1},
    "berry-cup": {"flour": 35, "liners": 1},
    "walnut": {"flour": 30, "cocoa": 12},
    "chip": {"flour": 22, "cocoa": 4},
    "double": {"flour": 22, "cocoa": 9},
    "banana": {"flour": 180},
    "gift": {"flour": 210, "cocoa": 60},
}


def seed_stock(db: Session, shop: str):
    db.add_all(
        Ingredient(workspace_id=shop, name=name, unit=unit, on_hand=amount)
        for name, (unit, amount) in OPENING.items()
    )
    db.flush()
    products = db.scalars(select(Product.sku).where(Product.workspace_id == shop))
    db.add_all(
        Recipe(workspace_id=shop, sku=sku, ingredient=name, amount=amount)
        for sku in products
        for name, amount in RECIPES.get(sku, {}).items()
    )
    db.flush()


def lock_workspace(db: Session, shop: str):
    if db.get_bind().dialect.name == "sqlite":
        # SQLite ignores FOR UPDATE. Acquire its writer lock before reading balances.
        db.execute(update(Workspace).where(Workspace.id == shop).values(name=Workspace.name))
        return
    db.execute(
        select(Workspace.id).where(Workspace.id == shop).with_for_update()
    ).scalar_one()


def stock_rows(db: Session, shop: str, lock=False):
    statement = (
        select(Ingredient)
        .where(Ingredient.workspace_id == shop)
        .order_by(Ingredient.name)
    )
    if lock:
        statement = statement.with_for_update()
    return {row.name: row for row in db.scalars(statement)}


def reservations(db: Session, shop: str, order_id: str | None):
    if not order_id:
        return {}
    rows = db.scalars(
        select(Reservation).where(
            Reservation.workspace_id == shop, Reservation.order_id == order_id
        )
    )
    return {row.ingredient: row for row in rows}


def requirements(db: Session, shop: str, items: list[dict]):
    recipes = {}
    for recipe in db.scalars(select(Recipe).where(Recipe.workspace_id == shop)):
        recipes.setdefault(recipe.sku, {})[recipe.ingredient] = recipe.amount
    needed = Counter()
    for item in items:
        recipe = recipes.get(item["sku"])
        if not recipe:
            raise HTTPException(409, "Recipe missing. Review stock before approval.")
        for name, amount in recipe.items():
            needed[name] += amount * item["quantity"]
    return needed, recipes


def impact(db: Session, shop: str, items: list[dict], target: str | None, capacity=None):
    rows = stock_rows(db, shop)
    old = reservations(db, shop, target)
    required, recipes = requirements(db, shop, items)
    available = {
        name: row.on_hand - row.reserved + (old[name].amount if name in old else 0)
        for name, row in rows.items()
    }
    changes = [
        {
            "ingredient": name,
            "unit": rows[name].unit,
            "available": available[name],
            "before": old[name].amount if name in old else 0,
            "after": required[name],
            "shortage": max(0, required[name] - available[name]),
        }
        for name in sorted(set(required) | set(old))
    ]
    alternatives = []
    if any(change["shortage"] for change in changes):
        for item in items:
            recipe = recipes[item["sku"]]
            limit = min(
                (available[name] - required[name] + amount * item["quantity"]) // amount
                for name, amount in recipe.items()
            )
            if capacity:
                remaining = capacity["limit"] - capacity["used"] - capacity["requested"]
                limit = min(limit, item["quantity"] + remaining // slot_units(item))
            if 0 < limit < item["quantity"] and all(
                count - recipe.get(name, 0) * (item["quantity"] - limit)
                <= available[name]
                for name, count in required.items()
            ):
                alternatives.append({"sku": item["sku"], "quantity": limit})
    return {"ingredients": changes, "alternatives": alternatives}


def reserve(db: Session, order: Order):
    shop = order.workspace_id
    rows = stock_rows(db, shop, lock=True)
    old = reservations(db, shop, order.id)
    needed, _ = requirements(db, shop, order.items)
    for name in sorted(set(old) | set(needed)):
        before = old[name].amount if name in old else 0
        delta = needed[name] - before
        if rows[name].reserved + delta > rows[name].on_hand:
            raise HTTPException(
                409, f"Insufficient {name}. Review the updated availability."
            )
        result = db.execute(
            update(Ingredient)
            .where(
                Ingredient.workspace_id == shop,
                Ingredient.name == name,
                Ingredient.reserved + delta <= Ingredient.on_hand,
                Ingredient.reserved + delta >= 0,
            )
            .values(reserved=Ingredient.reserved + delta)
        )
        if result.rowcount != 1:
            raise HTTPException(409, "Stock changed. Review the order again.")
        if name in old:
            if needed[name]:
                old[name].amount = needed[name]
            else:
                db.delete(old[name])
        else:
            db.add(
                Reservation(
                    workspace_id=shop,
                    order_id=order.id,
                    ingredient=name,
                    amount=needed[name],
                )
            )
    db.flush()


def settle(db: Session, order: Order, consume: bool):
    rows = stock_rows(db, order.workspace_id, lock=True)
    held = reservations(db, order.workspace_id, order.id)
    if not held:
        raise HTTPException(409, "Order has no active reservations.")
    consumed = []
    for name, reservation in held.items():
        rows[name].reserved -= reservation.amount
        if consume:
            rows[name].on_hand -= reservation.amount
            consumed.append({"ingredient": name, "unit": rows[name].unit, "amount": reservation.amount})
        db.delete(reservation)
    db.flush()
    return consumed


def record(
    db: Session,
    shop: str,
    order_id: str | None,
    key: str,
    kind: str,
    payload: dict,
    result: dict,
    *,
    at: datetime | None = None,
):
    db.add(
        Action(
            id=str(uuid4()),
            workspace_id=shop,
            order_id=order_id,
            request_key=key,
            kind=kind,
            payload=payload,
            outcome=result,
            created_at=at,
        )
    )


def replay(
    db: Session, shop: str, order_id: str | None, key: str, kind: str, payload: dict
):
    previous = db.scalar(
        select(Action).where(Action.workspace_id == shop, Action.request_key == key)
    )
    if previous:
        if (
            previous.kind != kind
            or previous.payload != payload
            or previous.order_id != order_id
        ):
            raise HTTPException(
                409, "This request key was used for a different action."
            )
        return previous.outcome
    return None
