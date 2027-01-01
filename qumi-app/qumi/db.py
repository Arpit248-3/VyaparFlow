"""Schema and transactions for one business per database."""

import hashlib
import os
import secrets
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    create_engine,
    event,
    select,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

DATA = Path(__file__).resolve().parents[1] / "data"


def now():
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Shop(Base):
    __tablename__ = "shop"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    default_capacity: Mapped[int]
    key_check: Mapped[str]
    __table_args__ = (CheckConstraint("id = 1 AND default_capacity >= 0"),)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str]


class Ingredient(Base):
    __tablename__ = "ingredients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)


class Inventory(Base):
    __tablename__ = "inventory"
    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id"), primary_key=True
    )
    unit: Mapped[str]
    on_hand: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (
        CheckConstraint("unit IN ('mg','ul','piece')"),
        CheckConstraint("on_hand >= 0"),
    )


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    price_paise: Mapped[int]
    time_units: Mapped[int]
    version: Mapped[int] = mapped_column(default=1)
    __table_args__ = (CheckConstraint("time_units > 0 AND price_paise > 0"),)


class Recipe(Base):
    __tablename__ = "recipes"
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("inventory.ingredient_id"), primary_key=True
    )
    amount: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (CheckConstraint("amount > 0"),)


class Capacity(Base):
    __tablename__ = "daily_capacity"
    pickup_date: Mapped[date] = mapped_column(primary_key=True)
    units: Mapped[int]
    __table_args__ = (CheckConstraint("units >= 0"),)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    customer_name: Mapped[str]
    pickup_date: Mapped[date] = mapped_column(index=True)
    status: Mapped[str]
    notes: Mapped[str]
    request_key: Mapped[str] = mapped_column(unique=True)
    request_digest: Mapped[str]
    source_digest: Mapped[str | None] = mapped_column(unique=True)
    fingerprint: Mapped[str] = mapped_column(index=True)
    repeat_of: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('confirmed','prepared','fulfilled','cancelled')"),
    )


class OrderLine(Base):
    __tablename__ = "order_lines"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    dish_name: Mapped[str]
    quantity: Mapped[int]
    price_paise: Mapped[int]
    time_units: Mapped[int]
    __table_args__ = (
        CheckConstraint("quantity > 0 AND price_paise > 0 AND time_units > 0"),
    )


class Reservation(Base):
    """Retain the exact recipe snapshot. Only confirmed orders reserve stock."""

    __tablename__ = "reservations"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("inventory.ingredient_id"), primary_key=True
    )
    amount: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (CheckConstraint("amount > 0"),)


class Movement(Base):
    __tablename__ = "stock_movements"
    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("inventory.ingredient_id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    amount: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str]
    request_key: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("amount <> 0"),)


class WeekLimit(Base):
    __tablename__ = "weekly_capacity"
    week_start: Mapped[date] = mapped_column(primary_key=True)
    units: Mapped[int]
    __table_args__ = (CheckConstraint("units >= 0"),)


class PrepRule(Base):
    __tablename__ = "prep_rules"
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    lead_days: Mapped[int]
    advance_days: Mapped[int]
    lag_days: Mapped[int]
    prep_units: Mapped[int]
    prep_ingredients: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        CheckConstraint(
            "lead_days BETWEEN 0 AND 7 AND advance_days BETWEEN 0 AND 7 AND lag_days BETWEEN 0 AND advance_days AND prep_units >= 0"
        ),
    )


class ProductionWork(Base):
    __tablename__ = "production_work"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"))
    production_date: Mapped[date] = mapped_column(index=True)
    stage: Mapped[str]
    units: Mapped[int]
    # Frozen ingredient ID -> base-unit quantity consumed for this work.
    materials: Mapped[dict] = mapped_column(JSON)
    complete: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (CheckConstraint("units > 0 AND stage IN ('prep', 'finish')"),)


def backfill_work(db):
    # Existing orders already have immutable pickup-day work and ingredient totals.
    missing = select(Order).where(
        ~select(ProductionWork.id).where(ProductionWork.order_id == Order.id).exists()
    )
    for order in db.scalars(missing):
        holds = {
            str(h.ingredient_id): h.amount
            for h in db.scalars(
                select(Reservation).where(Reservation.order_id == order.id)
            )
        }
        for line in db.scalars(select(OrderLine).where(OrderLine.order_id == order.id)):
            db.add(
                ProductionWork(
                    order_id=order.id,
                    dish_id=line.dish_id,
                    production_date=order.pickup_date,
                    stage="finish",
                    units=line.time_units * line.quantity,
                    materials=holds,
                    complete=order.status in ("prepared", "fulfilled"),
                )
            )
            holds = {}


def read_key():
    configured = os.getenv("QUMI_KEY")
    if configured:
        if len(configured) < 32:
            raise RuntimeError("Use at least 32 random characters for QUMI_KEY.")
        return configured.encode()
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / "identity.key"
    if not path.exists():
        try:
            with path.open("xb") as file:
                file.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
    key = path.read_bytes()
    if len(key) != 32:
        raise RuntimeError("Restore data/identity.key from your business backup.")
    return key


def make_engine(url):
    engine = create_engine(url, hide_parameters=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def settings(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=15000")

    return engine


@contextmanager
def transaction(engine, write=False):
    # Lock BEFORE any availability, identity or replay lookup. Every writer uses this lock.
    with Session(engine, expire_on_commit=False) as db, db.begin():
        if engine.dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE" if write else "BEGIN"))
        elif write:
            db.execute(select(Shop.id).where(Shop.id == 1).with_for_update())
        else:
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        yield db


def initialize(engine, key):
    Base.metadata.create_all(engine)
    with transaction(engine, write=True) as db:
        shop = db.get(Shop, 1)
        check = hashlib.sha256(key).hexdigest()
        if shop:
            if check != shop.key_check:
                raise RuntimeError(
                    "Identity key changed. Restore this shop’s original key."
                )
            backfill_work(db)
            return
        db.add(Shop(id=1, name="Whisk & Bloom", default_capacity=24, key_check=check))
        # Starter recipes use milligrams, microlitres and countable pieces.
        ingredients = [
            ("Flour", "mg", 5000000),
            ("Cocoa powder", "mg", 600000),
            ("Eggs", "piece", 24),
            ("Baking powder", "mg", 125000),
            ("Milk", "ul", 3000000),
            ("Sugar", "mg", 2500000),
            ("Cupcake liners", "piece", 20),
        ]
        ids = {}
        for name, unit, amount in ingredients:
            item = Ingredient(name=name)
            db.add(item)
            db.flush()
            ids[name] = item.id
            db.add(Inventory(ingredient_id=item.id, unit=unit, on_hand=amount))
        db.flush()
        recipes = [
            (
                "Chocolate truffle cake",
                85000,
                6,
                {
                    "Flour": 250000,
                    "Cocoa powder": 40000,
                    "Eggs": 2,
                    "Baking powder": 5000,
                    "Milk": 120000,
                    "Sugar": 150000,
                },
            ),
            (
                "Vanilla cake",
                65000,
                6,
                {
                    "Flour": 220000,
                    "Eggs": 2,
                    "Baking powder": 4500,
                    "Milk": 150000,
                    "Sugar": 140000,
                },
            ),
            (
                "Chocolate cupcake",
                8000,
                1,
                {
                    "Flour": 35000,
                    "Cocoa powder": 8000,
                    "Milk": 30000,
                    "Sugar": 18000,
                    "Cupcake liners": 1,
                },
            ),
            (
                "Classic brownie",
                9000,
                1,
                {"Flour": 30000, "Cocoa powder": 15000, "Sugar": 20000},
            ),
        ]
        for name, price, units, recipe in recipes:
            dish = Dish(name=name, price_paise=price, time_units=units)
            db.add(dish)
            db.flush()
            for ingredient, amount in recipe.items():
                db.add(
                    Recipe(
                        dish_id=dish.id, ingredient_id=ids[ingredient], amount=amount
                    )
                )
