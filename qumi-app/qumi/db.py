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
    TypeDecorator,
    UniqueConstraint,
    create_engine,
    event,
    false,
    inspect,
    select,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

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
    allow_expected_deliveries: Mapped[bool] = mapped_column(
        default=False, server_default=false()
    )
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
    revision: Mapped[int] = mapped_column(default=1, server_default="1")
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
    # Oldest first. Each batch records the offer accepted for those units.
    batches: Mapped[list | None] = mapped_column(JSON)
    quantity: Mapped[int]
    price_paise: Mapped[int]
    time_units: Mapped[int]
    __table_args__ = (
        CheckConstraint("quantity > 0 AND price_paise > 0 AND time_units > 0"),
    )

    def amounts(self):
        return self.batches or [
            {
                "quantity": self.quantity,
                "price_paise": self.price_paise,
                "time_units": self.time_units,
                "name": self.dish_name,
            }
        ]

    @property
    def subtotal(self):
        return sum(b["price_paise"] * b["quantity"] for b in self.amounts())

    @property
    def workload(self):
        return sum(b["time_units"] * b["quantity"] for b in self.amounts())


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
    slot_id: Mapped[int | None] = mapped_column(
        ForeignKey("capacity_slots.id"), nullable=True
    )
    slot: Mapped["CapacitySlot | None"] = relationship(lazy="selectin")
    # Frozen ingredient ID -> base-unit quantity consumed for this work.
    materials: Mapped[dict] = mapped_column(JSON)
    complete: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (CheckConstraint("units > 0 AND stage IN ('prep', 'finish')"),)


class UTCDateTime(TypeDecorator):
    """SQLite drops the offset on read. All timestamps are stored in UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("A timezone is required.")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return (
            value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        )


class InboxMessage(Base):
    __tablename__ = "inbox_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_digest: Mapped[str] = mapped_column(unique=True)
    customer_id: Mapped[str] = mapped_column(String(64))
    proposal: Mapped[dict] = mapped_column(JSON)
    review_digest: Mapped[str | None] = mapped_column(String(64))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    dismissed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)


class OrderChange(Base):
    __tablename__ = "order_changes"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    revision: Mapped[int]
    request_key: Mapped[str] = mapped_column(unique=True)
    request_digest: Mapped[str]
    source_digest: Mapped[str | None] = mapped_column(unique=True)
    previous: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    __table_args__ = (UniqueConstraint("order_id", "revision"),)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    provider: Mapped[str]
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str]
    request_key: Mapped[str] = mapped_column(unique=True)
    request_digest: Mapped[str]
    provider_txn_ref: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=now, onupdate=now
    )
    __table_args__ = (
        CheckConstraint("amount_paise > 0"),
        CheckConstraint("status IN ('pending','captured','failed')"),
    )


class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"), index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str]
    reason: Mapped[str]
    request_key: Mapped[str] = mapped_column(unique=True)
    request_digest: Mapped[str]
    provider_refund_ref: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    __table_args__ = (
        CheckConstraint("amount_paise > 0"),
        CheckConstraint("status IN ('pending','processed','failed')"),
    )


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str]
    account_id: Mapped[str] = mapped_column(default="default", server_default="default")
    provider_event_id: Mapped[str]
    event_type: Mapped[str]
    payload_digest: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"))
    refund_id: Mapped[int | None] = mapped_column(ForeignKey("refunds.id"))
    processed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    __table_args__ = (UniqueConstraint("provider", "account_id", "provider_event_id"),)


class StockDelivery(Base):
    __tablename__ = "stock_deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_name: Mapped[str]
    expected_date: Mapped[date] = mapped_column(index=True)
    status: Mapped[str]
    request_key: Mapped[str] = mapped_column(unique=True)
    receipt_key: Mapped[str | None] = mapped_column(unique=True)
    received_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('scheduled','received','cancelled')"),
        CheckConstraint(
            "(status = 'received' AND received_at IS NOT NULL AND receipt_key IS NOT NULL) OR "
            "(status <> 'received' AND received_at IS NULL AND receipt_key IS NULL)"
        ),
    )


class StockDeliveryLine(Base):
    __tablename__ = "stock_delivery_lines"
    delivery_id: Mapped[int] = mapped_column(
        ForeignKey("stock_deliveries.id"), primary_key=True
    )
    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("inventory.ingredient_id"), primary_key=True
    )
    expected_amount: Mapped[int] = mapped_column(BigInteger)
    received_amount: Mapped[int | None] = mapped_column(BigInteger)
    __table_args__ = (
        CheckConstraint("expected_amount > 0"),
        CheckConstraint("received_amount IS NULL OR received_amount >= 0"),
    )


class CapacitySlot(Base):
    __tablename__ = "capacity_slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    production_date: Mapped[date] = mapped_column(index=True)
    start_hour: Mapped[int]
    end_hour: Mapped[int]
    units: Mapped[int]
    __table_args__ = (
        CheckConstraint("start_hour BETWEEN 0 AND 23"),
        CheckConstraint("end_hour BETWEEN 1 AND 24 AND end_hour > start_hour"),
        CheckConstraint("units >= 0"),
        UniqueConstraint("production_date", "start_hour", "end_hour"),
    )


def upgrade_columns(db):
    schema = inspect(db.connection())
    if "review_digest" not in {c["name"] for c in schema.get_columns("inbox_messages")}:
        db.execute(
            text("ALTER TABLE inbox_messages ADD COLUMN review_digest VARCHAR(64)")
        )
    if "batches" not in {c["name"] for c in schema.get_columns("order_lines")}:
        db.execute(text("ALTER TABLE order_lines ADD COLUMN batches JSON"))
    if "revision" not in {c["name"] for c in schema.get_columns("orders")}:
        db.execute(
            text("ALTER TABLE orders ADD COLUMN revision INTEGER DEFAULT 1 NOT NULL")
        )
    if "allow_expected_deliveries" not in {
        c["name"] for c in schema.get_columns("shop")
    }:
        db.execute(
            text(
                "ALTER TABLE shop ADD COLUMN allow_expected_deliveries BOOLEAN DEFAULT FALSE NOT NULL"
            )
        )
    if "slot_id" not in {c["name"] for c in schema.get_columns("production_work")}:
        db.execute(
            text(
                "ALTER TABLE production_work ADD COLUMN slot_id INTEGER REFERENCES capacity_slots(id)"
            )
        )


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
                    units=line.workload,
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
        upgrade_columns(db)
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
