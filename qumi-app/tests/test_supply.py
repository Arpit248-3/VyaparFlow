from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

from helpers import START, basket, eggs, place, preview, stage, state
from sqlalchemy import select

from qumi import api
from qumi.db import Movement, transaction


def settings(desk, enabled, limit=24):
    return desk.put(
        "/api/shop",
        json={
            "name": "Shop",
            "default_capacity": limit,
            "allow_expected_deliveries": enabled,
        },
    )


def adjust(desk, change):
    return desk.post(
        "/api/inventory/adjust",
        json={
            "ingredient_id": eggs(desk)["id"],
            "amount": change,
            "reason": "Count",
            "request_key": str(uuid4()),
        },
    )


def shipment(desk, count=2):
    return {
        "supplier_name": "Farm",
        "expected_date": "2027-02-01",
        "request_key": "farm-1",
        "lines": [{"ingredient_id": eggs(desk)["id"], "expected_amount": count}],
    }


def test_delivery_projection_and_physical_stock(desk, monkeypatch):
    assert adjust(desk, -24).is_success
    request = shipment(desk)
    delivery = desk.post("/api/deliveries", json=request).raise_for_status().json()
    path = f"/api/deliveries/{delivery['id']}"
    assert desk.post("/api/deliveries", json=request).json()["replayed"]
    assert desk.post("/api/deliveries", json=shipment(desk, 3)).status_code == 409
    assert not preview(desk, basket(day=2))["available"]
    assert settings(desk, True).is_success
    early = preview(desk, basket(day=1))
    assert not early["available"] and "2027-02-01" in early["other_dates"]
    order = place(desk, basket(day=2)).raise_for_status().json()["order"]
    assert eggs(desk)["held"] == 2 and eggs(desk)["on_hand"] == 0
    assert "2027-02-01" in desk.post(path + "/cancel").json()["detail"]
    assert settings(desk, False).status_code == 409
    assert not preview(desk, basket(day=4))["available"]
    monkeypatch.setattr(api, "today", lambda: START + timedelta(days=2))
    before = state(desk)["inventory"]
    assert stage(desk, order["id"], "prepare").status_code == 409
    assert state(desk)["inventory"] == before

    def receive(_):
        return desk.post(path + "/receive", json={"receipt_key": "receipt-1"})

    with ThreadPoolExecutor(3) as pool:
        received = list(pool.map(receive, range(3)))
    assert sum(r.json()["replayed"] for r in received) == 2
    assert eggs(desk)["on_hand"] == 2
    assert not preview(desk, basket(day=4))["available"]
    assert (
        desk.post(path + "/receive", json={"receipt_key": "changed"}).status_code == 409
    )
    assert desk.post(path + "/cancel").status_code == 409
    assert settings(desk, False).is_success
    assert stage(desk, order["id"], "prepare").is_success
    assert eggs(desk)["on_hand"] == eggs(desk)["held"] == 0
    with transaction(desk.app.state.engine) as db:
        movements = db.scalars(
            select(Movement).where(Movement.reason == f"Delivery #{delivery['id']}")
        ).all()
        assert len(movements) == 1 and movements[0].amount == 2


def test_short_receipt_keeps_holds_and_allows_restock(desk):
    assert adjust(desk, -24).is_success
    assert settings(desk, True).is_success
    data = shipment(desk)
    other = next(i for i in state(desk)["inventory"] if i["name"] == "Flour")
    data["lines"].append({"ingredient_id": other["id"], "expected_amount": 100})
    delivery = desk.post("/api/deliveries", json=data).json()
    path = f"/api/deliveries/{delivery['id']}/receive"
    assert place(desk, basket(day=3)).is_success
    receipt = {
        "receipt_key": "r",
        "lines": [{"ingredient_id": eggs(desk)["id"], "received_amount": 0}],
    }
    assert (
        "Eggs" in desk.post(path, json=receipt).raise_for_status().json()["shortfall"]
    )
    assert desk.post(path, json={"receipt_key": "r"}).status_code == 409
    assert eggs(desk)["on_hand"] == 0 and eggs(desk)["held"] == 2
    assert state(desk)["shortfall"]
    assert adjust(desk, 1).is_success and adjust(desk, 1).is_success
    assert not state(desk)["shortfall"]
    assert adjust(desk, -1).status_code == 409
    assert (
        next(i for i in state(desk)["inventory"] if i["id"] == other["id"])["on_hand"]
        == other["on_hand"] + 100
    )
    assert desk.get("/api/deliveries").json()[0]["status"] == "received"


def test_supply_must_arrive_before_prep_and_protect_later_order(desk):
    assert adjust(desk, -24).is_success
    assert settings(desk, True).is_success
    dish = state(desk)["dishes"][0]
    dish_id = dish.pop("id")
    dish.update(
        advance_days=2,
        lag_days=1,
        prep_units=4,
        recipe=[{"ingredient_id": eggs(desk)["id"], "amount": 2, "stage": "prep"}],
    )
    assert desk.put(f"/api/dishes/{dish_id}", json=dish).is_success
    assert desk.post("/api/deliveries", json=shipment(desk)).is_success
    assert "2027-01-31" in preview(desk, basket(day=2))["reason"]
    assert place(desk, basket(day=6)).is_success
    assert not preview(desk, basket(day=3))["available"]
    assert adjust(desk, 2).is_success
    assert place(desk, basket(day=2)).is_success
    assert adjust(desk, -1).status_code == 409


def test_slots_drift_limits_and_cancellation(desk):
    path = "/api/capacity-slots"
    first = {
        "production_date": "2027-01-31",
        "start_hour": 9,
        "end_hour": 12,
        "units": 6,
    }
    second = {**first, "start_hour": 13, "end_hour": 16}
    slot = desk.put(path, json=first).raise_for_status().json()["id"]
    assert desk.put(path, json={**first, "start_hour": 10}).status_code == 409
    assert desk.put(path, json={**second, "units": 19}).status_code == 409
    later = desk.put(path, json=second).json()["id"]
    assert desk.put("/api/capacity/2027-01-31", json={"units": 11}).status_code == 409
    assert settings(desk, False, 10).status_code == 409
    draft = basket(phone="+12025550136")
    initial = preview(desk, draft)
    assert initial["work"][0]["slot_id"] == slot
    order = place(desk, basket(slot_id=slot)).raise_for_status().json()["order"]
    assert order["work"][0]["start_hour"] == 9
    updated = preview(desk, draft)
    assert updated["available"] and updated["work"][0]["slot_id"] == later
    assert updated["quote"] != initial["quote"]
    stale = desk.post("/api/orders", json={**draft, "quote": initial["quote"]})
    assert stale.status_code == 409
    assert "production schedule changed" in stale.json()["detail"]
    assert not preview(desk, basket(day=2, slot_id=slot))["available"]
    assert desk.put(path, json={**first, "units": 5}).status_code == 409
    assert place(desk, draft).json()["order"]["work"][0]["slot_id"] == later
    assert not preview(desk, basket())["available"]
    assert stage(desk, order["id"], "cancel").is_success
    assert state(desk)["slots"][0]["free"] == 6
    assert preview(desk, basket())["available"]


def test_prep_can_swap_days_to_wait_for_ingredients(desk):
    assert adjust(desk, -24).is_success
    assert settings(desk, True).is_success
    assert desk.post("/api/deliveries", json=shipment(desk)).is_success
    for dish in state(desk)["dishes"][:2]:
        item = dish.pop("id")
        dish.update(advance_days=2, lag_days=1, prep_units=4)
        if item == 1:
            # The other cake needs Monday's delivery. Move this one to Sunday.
            dish["recipe"] = [
                r for r in dish["recipe"] if r["ingredient_id"] != eggs(desk)["id"]
            ]
        for row in dish["recipe"]:
            row["stage"] = "prep"
        assert desk.put(f"/api/dishes/{item}", json=dish).is_success
    assert desk.put("/api/capacity/2027-02-01", json={"units": 4}).is_success
    draft = basket(day=3)
    draft["items"].append({"dish_id": 2, "quantity": 1})
    order = place(desk, draft).raise_for_status().json()["order"]
    assert [
        (w["dish_id"], w["date"]) for w in order["work"] if w["stage"] == "prep"
    ] == [(1, "2027-01-31"), (2, "2027-02-01")]


def test_delivery_cancellation_and_booking_serialize(desk):
    assert settings(desk, True).is_success and adjust(desk, -24).is_success
    delivery = desk.post("/api/deliveries", json=shipment(desk)).json()
    draft = basket(day=3)
    payload = {**draft, "quote": preview(desk, draft)["quote"]}
    with ThreadPoolExecutor(2) as pool:
        cancel = pool.submit(desk.post, f"/api/deliveries/{delivery['id']}/cancel")
        book = pool.submit(desk.post, "/api/orders", json=payload)
    assert sorted([cancel.result().status_code, book.result().status_code]) == [
        200,
        409,
    ]
    snapshot = state(desk)
    assert (snapshot["deliveries"][0]["status"] == "scheduled") == bool(
        snapshot["orders"]
    )
    assert snapshot["shortfall"] is None


def test_wednesday_delivery_only_covers_later_orders(desk, monkeypatch):
    assert adjust(desk, -24).is_success
    assert settings(desk, True).is_success
    delivery = (
        desk.post(
            "/api/deliveries", json={**shipment(desk), "expected_date": "2027-02-03"}
        )
        .raise_for_status()
        .json()
    )
    path = f"/api/deliveries/{delivery['id']}"

    early = place(desk, basket(day=3))  # Tuesday
    assert early.status_code == 409
    assert "2027-02-02" in early.json()["detail"]["plan"]["reason"]
    assert place(desk, basket(day=5)).is_success  # Thursday
    assert desk.post(path + "/cancel").status_code == 409
    assert eggs(desk)["on_hand"] == 0

    monkeypatch.setattr(api, "today", lambda: START + timedelta(days=4))
    assert desk.post(path + "/receive", json={"receipt_key": "wednesday"}).is_success
    egg = eggs(desk)
    assert egg["on_hand"] == egg["held"] == 2
    with transaction(desk.app.state.engine) as db:
        movement = db.scalars(
            select(Movement).where(Movement.request_key == f"wednesday:{egg['id']}")
        ).one()
        assert movement.ingredient_id == egg["id"] and movement.amount == 2
    assert place(desk, basket(day=6)).status_code == 409


def test_unslotted_day_uses_daily_limit(desk):
    day = "2027-01-31"
    assert desk.put(f"/api/capacity/{day}", json={"units": 6}).is_success
    order = place(desk, basket()).raise_for_status().json()["order"]
    assert order["work"][0]["slot_id"] is None
    full = place(desk, basket(phone="+12025550136"))
    assert full.status_code == 409
    assert "pickup day's remaining capacity" in full.json()["detail"]["plan"]["reason"]
