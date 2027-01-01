import os
from collections import Counter
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .db import (
    DATA,
    Capacity,
    Dish,
    InboxMessage,
    Ingredient,
    Inventory,
    Movement,
    Order,
    OrderChange,
    PrepRule,
    Recipe,
    Shop,
    WeekLimit,
    initialize,
    make_engine,
    read_key,
    transaction,
)
from .deliveries import (
    DeliveryInput,
    ReceiptInput,
    cancel_delivery,
    deliveries,
    receive_delivery,
    schedule_delivery,
)
from .inbox import (
    DraftTarget,
    Incoming,
    Lookup,
    ReviewedSource,
    matches,
    pending,
    replay_review,
    reviewed_draft,
    submit,
)
from .intake import Message, interpret
from .orders import (
    MAX_STOCK,
    Amendment,
    Amount,
    ApprovedAmendment,
    Basket,
    Confirmation,
    Input,
    Label,
    PositiveID,
    capacity_slots,
    change_stage,
    check_day,
    checkout,
    editable_order,
    get_order,
    identify,
    inventory,
    menu,
    order_list,
    projection_problem,
    save_slot,
    schedule,
    slot_totals,
    today,
)
from .payments import (
    PaymentInput,
    RefundInput,
    apply_event,
    record_payment,
    record_refund,
    signed_payload,
)
from .planner import monday


class StockItem(Input):
    name: Label
    unit: Literal["mg", "ul", "piece"]
    on_hand: int = Field(strict=True, ge=0, le=MAX_STOCK)


class Adjustment(Input):
    ingredient_id: PositiveID
    amount: int = Field(strict=True, ge=-MAX_STOCK, le=MAX_STOCK)
    reason: str = Field(min_length=1, max_length=120)
    request_key: UUID


class Component(Input):
    ingredient_id: PositiveID
    amount: Amount
    stage: Literal["prep", "finish"] = "finish"


class RecipeInput(Input):
    name: Label
    price_paise: int = Field(strict=True, ge=1, le=100000000)
    time_units: int = Field(strict=True, ge=1, le=10000)
    recipe: list[Component] = Field(min_length=1, max_length=100)
    version: PositiveID | None = None
    lead_days: int = Field(default=0, strict=True, ge=0, le=7)
    advance_days: int = Field(default=0, strict=True, ge=0, le=7)
    lag_days: int = Field(default=0, strict=True, ge=0, le=7)
    prep_units: int = Field(default=0, strict=True, ge=0, le=9999)


class DayInput(Input):
    units: int = Field(strict=True, ge=0, le=10000)


class WeekInput(Input):
    units: int = Field(strict=True, ge=0, le=70000)


class SlotInput(DayInput):
    production_date: date
    start_hour: int = Field(strict=True, ge=0, le=23)
    end_hour: int = Field(strict=True, ge=1, le=24)


class SettingsInput(Input):
    allow_expected_deliveries: bool | None = Field(default=None, strict=True)
    name: Label
    default_capacity: int = Field(strict=True, ge=0, le=10000)


class Stage(Input):
    revision: PositiveID | None = None
    inbox_id: PositiveID | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=32)
    action: Literal["prepare", "fulfil", "cancel"]
    production_date: date | None = None


def create_app(url=None, key=None):
    @asynccontextmanager
    async def lifespan(app):
        if not (url or os.getenv("QUMI_DATABASE_URL")):
            DATA.mkdir(parents=True, exist_ok=True)
        app.state.key = key or read_key()
        app.state.engine = make_engine(
            url or os.getenv("QUMI_DATABASE_URL") or f"sqlite:///{DATA / 'qumi.db'}"
        )
        try:
            initialize(app.state.engine, app.state.key)
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="Qumi", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        webhook = request.method == "POST" and request.url.path.startswith(
            "/api/webhooks/payments/"
        )
        if request.method != "GET" and not webhook:
            origin = request.headers.get("origin")
            if (
                origin and origin != str(request.base_url).rstrip("/")
            ) or request.headers.get("x-qumi") != "1":
                return JSONResponse(
                    {"detail": "Use the local order desk."}, status_code=403
                )
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_, exc):
        first = exc.errors()[0]
        field = " ".join(str(x) for x in first["loc"][1:]).replace("_", " ")
        return JSONResponse(
            {"detail": f"Check {field}. {first['msg']}"}, status_code=422
        )

    @app.exception_handler(IntegrityError)
    async def conflict(_, exc):
        return JSONResponse(
            {
                "detail": "That record conflicts with an existing one. Refresh and review."
            },
            status_code=409,
        )

    def session(write=False):
        return transaction(app.state.engine, write=write)

    @app.get("/api/desk")
    def desk():
        with session() as db:
            start = today()
            shop = db.get(Shop, 1)
            return {
                "name": shop.name,
                "inbox_enabled": True,
                "allow_expected_deliveries": shop.allow_expected_deliveries,
                "deliveries": deliveries(db),
                "slots": capacity_slots(db, start),
                "shortfall": projection_problem(db, start),
                "default_capacity": shop.default_capacity,
                "schedule": schedule(db, start),
                "inventory": inventory(db, start),
                "dishes": menu(db),
                "orders": order_list(db, start),
            }

    @app.get("/api/catalog")
    def catalog():
        with session() as db:
            start = today()
            return {
                "today": start,
                "timezone": "Asia/Kolkata",
                "dishes": [
                    {"dish_id": d.id, "name": d.name}
                    for d in db.scalars(select(Dish).order_by(Dish.id))
                ],
                "slots": capacity_slots(db, start),
            }

    @app.post("/api/inbox")
    def submit_message(data: Incoming):
        with session(write=True) as db:
            return submit(db, app.state.key, data)

    @app.post("/api/inbox/review-status")
    def review_status(data: ReviewedSource):
        with session() as db:
            return replay_review(db, app.state.key, data)

    @app.get("/api/inbox")
    def list_messages():
        with session() as db:
            return pending(db)

    @app.post("/api/inbox/{inbox_id}/draft")
    def draft_message(inbox_id: int, data: DraftTarget):
        with session() as db:
            return reviewed_draft(db, inbox_id, data)

    @app.post("/api/inbox/{inbox_id}/dismiss")
    def dismiss(inbox_id: int):
        with session(write=True) as db:
            message = db.get(InboxMessage, inbox_id)
            if not message:
                raise HTTPException(404, "Message unavailable.")
            if message.order_id:
                raise HTTPException(409, "Message already applied.")
            message.dismissed = True
            return {"dismissed": True}

    @app.post("/api/orders/lookup")
    def lookup(data: Lookup):
        with session() as db:
            cid, _ = identify(db, app.state.key, data.phone, data.inbox_id)
            return matches(db, cid, data.order_id)

    @app.get("/api/orders/{order_id}")
    def order_details(order_id: int):
        with session() as db:
            order = db.get(Order, order_id)
            if not order:
                raise HTTPException(404, "Order unavailable.")
            return {
                **get_order(db, order),
                "history": [
                    {"changed_at": row.created_at, "previous": row.previous}
                    for row in db.scalars(
                        select(OrderChange)
                        .where(OrderChange.order_id == order_id)
                        .order_by(OrderChange.revision)
                    )
                ],
            }

    @app.post("/api/orders/{order_id}/preview")
    def preview_change(order_id: int, data: Amendment):
        with session() as db:
            return checkout(db, app.state.key, data, today(), order_id=order_id)

    @app.put("/api/orders/{order_id}")
    def change_order(order_id: int, data: ApprovedAmendment):
        with session(write=True) as db:
            return checkout(
                db, app.state.key, data, today(), commit=True, order_id=order_id
            )

    @app.post("/api/interpret")
    def intake(data: Message):
        with session() as db:
            dishes = menu(db)
        return interpret(data, dishes, today())

    @app.post("/api/preview")
    def preview(data: Basket):
        with session() as db:
            return checkout(db, app.state.key, data, today())

    @app.post("/api/orders")
    def confirm(data: Confirmation):
        with session(write=True) as db:
            return checkout(db, app.state.key, data, today(), commit=True)

    @app.post("/api/orders/{order_id}/stage")
    def stage(order_id: int, data: Stage):
        with session(write=True) as db:
            message = None
            if data.inbox_id or data.phone:
                if data.action != "cancel" or not data.revision:
                    raise HTTPException(
                        422, "Message cancellation requires the reviewed revision."
                    )
                cid, message = identify(db, app.state.key, data.phone, data.inbox_id)
                if message and message.order_id:
                    if (
                        message.order_id != order_id
                        or db.get(Order, order_id).status != "cancelled"
                    ):
                        raise HTTPException(
                            409, "This message has already been handled."
                        )
                    return get_order(db, db.get(Order, order_id))
                editable_order(db, order_id, cid, data.revision)
            elif data.revision:
                order = db.get(Order, order_id)
                if not order:
                    raise HTTPException(404, "Order unavailable.")
                if order.revision != data.revision:
                    raise HTTPException(
                        409, "Order changed. Review the current order first."
                    )
            result = change_stage(
                db, order_id, data.action, data.production_date, today()
            )
            if message:
                message.order_id = order_id
            return result

    @app.post("/api/orders/{order_id}/payments")
    def payment(order_id: int, data: PaymentInput):
        with session(write=True) as db:
            return record_payment(db, app.state.key, order_id, data)

    @app.post("/api/payments/{payment_id}/refunds")
    def refund(payment_id: int, data: RefundInput):
        with session(write=True) as db:
            return record_refund(db, app.state.key, payment_id, data)

    @app.post("/api/webhooks/payments/{provider}")
    def webhook(provider: str, signed: Annotated[tuple, Depends(signed_payload)]):
        with session(write=True) as db:
            return apply_event(db, app.state.key, provider, *signed)

    @app.get("/api/deliveries")
    def list_deliveries():
        with session() as db:
            return deliveries(db)

    @app.post("/api/deliveries")
    def expected(data: DeliveryInput):
        with session(write=True) as db:
            return schedule_delivery(db, data, today())

    @app.post("/api/deliveries/{delivery_id}/receive")
    def receive(delivery_id: int, data: ReceiptInput):
        with session(write=True) as db:
            return receive_delivery(db, delivery_id, data, today())

    @app.post("/api/deliveries/{delivery_id}/cancel")
    def cancel_expected(delivery_id: int):
        with session(write=True) as db:
            return cancel_delivery(db, delivery_id, today())

    @app.put("/api/capacity-slots")
    def set_slot(data: SlotInput):
        with session(write=True) as db:
            return save_slot(db, today(), data)

    @app.put("/api/capacity/{day}")
    def set_capacity(day: date, data: DayInput):
        with session(write=True) as db:
            start = today()
            check_day(day, start)
            slot = next(item for item in schedule(db, start) if item["date"] == day)
            if data.units < slot_totals(db, start)[day]:
                raise HTTPException(409, "Reduce the finishing slots first.")
            if data.units < slot["used"]:
                raise HTTPException(
                    409, "The new limit would be below already booked work."
                )
            db.merge(Capacity(pickup_date=day, units=data.units))
        return {"saved": True}

    @app.put("/api/weekly-capacity/{week}")
    def set_weekly_capacity(week: date, data: WeekInput):
        with session(write=True) as db:
            slot = next(
                (day for day in schedule(db, today()) if day["week_start"] == week),
                None,
            )
            if slot is None or week != monday(week):
                raise HTTPException(422, "Choose a week shown in the booking calendar.")
            if data.units < slot["week_used"]:
                raise HTTPException(
                    409, "The weekly limit would be below already booked work."
                )
            db.merge(WeekLimit(week_start=week, units=data.units))
        return {"saved": True}

    @app.put("/api/shop")
    def settings(data: SettingsInput):
        with session(write=True) as db:
            start = today()
            allocated = slot_totals(db, start)
            if any(
                max(day["used"], allocated[day["date"]]) > data.default_capacity
                and not day["custom"]
                for day in schedule(db, start)
            ):
                raise HTTPException(
                    409,
                    "A day already has more work than that limit. Set its own limit first.",
                )
            shop = db.get(Shop, 1)
            if data.allow_expected_deliveries is not None:
                disabling = (
                    shop.allow_expected_deliveries
                    and not data.allow_expected_deliveries
                )
                shop.allow_expected_deliveries = data.allow_expected_deliveries
                if disabling and (problem := projection_problem(db, start)):
                    raise HTTPException(409, problem)
            shop.name = data.name
            shop.default_capacity = data.default_capacity
        return {"saved": True}

    @app.post("/api/ingredients")
    def add_ingredient(data: StockItem):
        with session(write=True) as db:
            if any(
                name.casefold() == data.name.casefold()
                for name in db.scalars(select(Ingredient.name))
            ):
                raise HTTPException(409, "That ingredient is already in inventory.")
            item = Ingredient(name=data.name)
            db.add(item)
            db.flush()
            db.add(
                Inventory(ingredient_id=item.id, unit=data.unit, on_hand=data.on_hand)
            )
            return {"id": item.id}

    @app.post("/api/inventory/adjust")
    def adjust(data: Adjustment):
        if data.amount == 0:
            raise HTTPException(422, "Enter a non-zero stock change.")
        with session(write=True) as db:
            key_value = str(data.request_key)
            previous = db.scalar(
                select(Movement).where(Movement.request_key == key_value)
            )
            if previous:
                if (previous.ingredient_id, previous.amount, previous.reason) != (
                    data.ingredient_id,
                    data.amount,
                    data.reason,
                ):
                    raise HTTPException(
                        409, "Request key already used for another movement."
                    )
                return {"id": previous.id, "replayed": True}
            stock = db.get(Inventory, data.ingredient_id)
            if not stock:
                raise HTTPException(404, "Ingredient unavailable.")
            if not 0 <= stock.on_hand + data.amount <= MAX_STOCK:
                raise HTTPException(
                    409, "Keep physical stock within range and above existing holds."
                )
            stock.on_hand += data.amount
            if data.amount < 0 and (
                problem := projection_problem(db, today(), {stock.ingredient_id})
            ):
                raise HTTPException(409, problem)
            entry = Movement(
                ingredient_id=stock.ingredient_id,
                amount=data.amount,
                reason=data.reason,
                request_key=key_value,
            )
            db.add(entry)
            db.flush()
            return {"id": entry.id, "replayed": False}

    def save_dish(data, dish_id=None):
        prep_ingredients = {
            str(part.ingredient_id): part.amount
            for part in data.recipe
            if part.stage == "prep"
        }
        if (
            data.lag_days > data.advance_days
            or data.prep_units >= data.time_units
            or (
                not data.prep_units
                and (prep_ingredients or data.lag_days or data.advance_days)
            )
        ):
            raise HTTPException(
                422,
                "Leave at least one finishing unit and use a lag within the advance prep window.",
            )
        with session(write=True) as db:
            components = {(part.ingredient_id, part.stage) for part in data.recipe}
            if len(components) != len(data.recipe) or not {
                item for item, _ in components
            }.issubset(set(db.scalars(select(Inventory.ingredient_id)))):
                raise HTTPException(
                    422, "Choose each inventory ingredient once per production stage."
                )
            for existing in db.scalars(select(Dish)):
                if (
                    existing.name.casefold() == data.name.casefold()
                    and existing.id != dish_id
                ):
                    raise HTTPException(409, "A dish with that name already exists.")
            if dish_id is None:
                dish = Dish()
                db.add(dish)
            else:
                dish = db.get(Dish, dish_id)
                if not dish or dish.version != data.version:
                    raise HTTPException(
                        409, "Recipe changed. Reload the menu and review."
                    )
                dish.version += 1
                db.execute(delete(Recipe).where(Recipe.dish_id == dish_id))
            dish.name = data.name
            dish.time_units = data.time_units
            dish.price_paise = data.price_paise
            db.flush()
            totals = Counter()
            for part in data.recipe:
                totals[part.ingredient_id] += part.amount
            db.add_all(
                Recipe(dish_id=dish.id, ingredient_id=item, amount=amount)
                for item, amount in totals.items()
            )
            db.merge(
                PrepRule(
                    dish_id=dish.id,
                    lead_days=data.lead_days,
                    advance_days=data.advance_days,
                    lag_days=data.lag_days,
                    prep_units=data.prep_units,
                    prep_ingredients=prep_ingredients,
                )
            )
            return {"id": dish.id}

    @app.post("/api/dishes")
    def add_dish(data: RecipeInput):
        return save_dish(data)

    @app.put("/api/dishes/{dish_id}")
    def update_dish(dish_id: int, data: RecipeInput):
        return save_dish(data, dish_id)

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
    return app
