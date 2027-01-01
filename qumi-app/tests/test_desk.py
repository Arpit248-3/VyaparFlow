from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from qumi import api
from qumi.api import create_app

START = date(2027, 1, 30)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "today", lambda: START)
    app = create_app(f"sqlite:///{tmp_path / 'desk.db'}", b"demo-business-key")
    with TestClient(app, headers={"X-Qumi": "1"}) as client:
        yield client


def basket(day=1, qty=1, phone="9876543210", dish_id=1, **extra):
    return dict(
        name="Mira",
        phone=phone,
        pickup_date=(START + timedelta(days=day)).isoformat(),
        request_key=str(uuid4()),
        items=[{"dish_id": dish_id, "quantity": qty}],
        **extra,
    )


def preview(client, payload):
    return client.post("/api/preview", json=payload).raise_for_status().json()


def place(client, payload, **extra):
    plan = preview(client, payload)
    return client.post("/api/orders", json={**payload, "quote": plan["quote"], **extra})


def state(client):
    return client.get("/api/desk").raise_for_status().json()


def eggs(client):
    return next(row for row in state(client)["inventory"] if row["name"] == "Eggs")


def stage(client, order, action):
    return client.post(f"/api/orders/{order}/stage", json={"action": action})


def test_customer_identity_replay_and_deliberate_repeat(desk, tmp_path):
    request = basket(source_id="wamid.abc")
    plan = preview(desk, request)
    payload = {**request, "quote": plan["quote"]}
    first = desk.post("/api/orders", json=payload).json()["order"]
    assert desk.post("/api/orders", json=payload).json()["replayed"]
    assert (
        preview(desk, basket(phone="+91 98765 43210", source_id="wamid.abc"))["order"]
        == first
    )
    assert (
        desk.post("/api/orders", json={**payload, "notes": "changed"}).status_code
        == 409
    )
    other = place(desk, basket(phone="+1 202-555-0136")).json()["order"]
    assert other["customer_ref"] != first["customer_ref"]
    repeat = basket(phone="+91-98765-43210", notes="please")
    assert preview(desk, repeat)["duplicate"]["id"] == first["id"]
    assert place(desk, repeat).status_code == 409
    order = place(desk, repeat, repeat_of=first["id"]).json()["order"]
    assert order["id"] != first["id"] and order["repeat_of"] == first["id"]
    assert place(desk, basket(), repeat_of=first["id"]).status_code == 409
    assert len(state(desk)["orders"]) == 3
    assert b"9876543210" not in (tmp_path / "desk.db").read_bytes()
    assert (
        desk.post("/api/preview", json=basket(phone="bogus number")).status_code == 422
    )


def test_time_limit_dates_and_release(desk):
    assert desk.put("/api/capacity/2027-01-31", json={"units": 9}).is_success
    first = place(desk, basket()).json()["order"]
    assert state(desk)["schedule"][1]["free"] == 3
    attempt = basket(phone="+12025550136")
    plan = preview(desk, attempt)
    assert not plan["available"] and "2027-02-01" in plan["other_dates"]
    assert place(desk, attempt).status_code == 409
    assert desk.put("/api/capacity/2027-01-31", json={"units": 5}).status_code == 409
    assert place(desk, basket(day=7)).is_success
    for day in [-1, 8]:
        assert desk.post("/api/preview", json=basket(day=day)).status_code == 422
    assert stage(desk, first["id"], "cancel").is_success
    assert stage(desk, first["id"], "cancel").is_success
    assert state(desk)["schedule"][1]["free"] == 9
    assert eggs(desk)["held"] == 2


def test_shared_stock_and_preparation(desk, monkeypatch):
    for day in (1, 2, 7):
        assert place(desk, basket(day, 4)).is_success
    assert eggs(desk)["held"] == 24 and eggs(desk)["on_hand"] == 24
    short = preview(desk, basket(day=3))
    assert not short["available"] and short["other_dates"] == []
    assert (
        next(item["missing"] for item in short["ingredients"] if item["name"] == "Eggs")
        == 2
    )
    assert place(desk, basket(day=3)).status_code == 409
    assert len(state(desk)["orders"]) == 3
    adjustment = {
        "ingredient_id": eggs(desk)["id"],
        "amount": 2,
        "reason": "delivery",
        "request_key": str(uuid4()),
    }
    endpoint = "/api/inventory/adjust"
    assert desk.post(endpoint, json={**adjustment, "amount": -1}).status_code == 409
    assert desk.post(endpoint, json=adjustment).is_success
    assert desk.post(endpoint, json=adjustment).json()["replayed"]
    assert place(desk, basket(day=3)).is_success
    assert stage(desk, 1, "prepare").status_code == 409
    monkeypatch.setattr(api, "today", lambda: START + timedelta(days=1))
    assert stage(desk, 1, "prepare").is_success
    assert stage(desk, 1, "prepare").is_success
    assert stage(desk, 1, "cancel").status_code == 409
    assert stage(desk, 1, "fulfil").is_success
    assert state(desk)["schedule"][0]["used"] == 24
    assert eggs(desk)["held"] == eggs(desk)["on_hand"] == 18
    monkeypatch.setattr(api, "today", lambda: START + timedelta(days=4))
    assert eggs(desk)["overdue"] == 10 and eggs(desk)["free"] == 0


def test_recipe_snapshot_and_stale_quote(desk, monkeypatch):
    assert [
        col["name"] for col in inspect(desk.app.state.engine).get_columns("ingredients")
    ] == ["id", "name"]
    recipe = state(desk)["dishes"][0]
    dish_id = recipe.pop("id")
    original = basket()
    assert place(desk, original).is_success
    payload = basket(day=2)
    plan = preview(desk, payload)
    recipe["recipe"] = [{"ingredient_id": eggs(desk)["id"], "amount": 5}]
    recipe["time_units"] = 3
    recipe["price_paise"] = 90000
    assert desk.put(f"/api/dishes/{dish_id}", json=recipe).is_success
    assert (
        desk.post("/api/orders", json={**payload, "quote": plan["quote"]}).status_code
        == 409
    )
    assert preview(desk, payload)["time_units"] == 3
    assert stage(desk, 1, "prepare").status_code == 409
    monkeypatch.setattr(api, "today", lambda: START + timedelta(days=1))
    assert stage(desk, 1, "prepare").is_success
    assert eggs(desk)["on_hand"] == 22
    assert state(desk)["schedule"][0]["used"] == 6
    assert state(desk)["orders"][0]["total_paise"] == 85000


def test_competing_orders_and_retries(desk):
    assert desk.put("/api/capacity/2027-01-31", json={"units": 6}).is_success
    requests = [basket(), basket(phone="+12025550136")]
    payloads = [{**item, "quote": preview(desk, item)["quote"]} for item in requests]

    def confirm(item):
        return desk.post("/api/orders", json=item)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(confirm, payloads * 2))
    assert sorted(r.status_code for r in results) == [200, 200, 409, 409]
    assert len(state(desk)["orders"]) == 1 and eggs(desk)["held"] == 2


def test_order_insensitive_duplicate_and_text_matching(desk):
    text = "two truffle cakes and three brownies day after tomorrow"
    result = desk.post("/api/interpret", json={"text": text}).json()
    assert result["pickup_date"] == "2027-02-01"
    payload = basket(day=2)
    payload["items"] = result["items"]
    assert preview(desk, payload)["time_units"] == 15
    assert place(desk, payload).is_success
    payload["items"].reverse()
    payload["request_key"] = str(uuid4())
    assert place(desk, payload).status_code == 409
    assert len(state(desk)["orders"]) == 1


def test_stock_race_across_days_and_concurrent_repeats(desk):
    egg = eggs(desk)
    desk.post(
        "/api/inventory/adjust",
        json={
            "ingredient_id": egg["id"],
            "amount": -22,
            "reason": "Only two eggs left",
            "request_key": str(uuid4()),
        },
    ).raise_for_status()
    drafts = [basket(day=1), basket(day=7)]
    plans = [{**item, "quote": preview(desk, item)["quote"]} for item in drafts]

    def book(item):
        return desk.post("/api/orders", json=item)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(book, plans))
    assert sorted(r.status_code for r in results) == [200, 409]
    conflict = next(r for r in results if r.status_code == 409)
    assert any(
        row["name"] == "Eggs" and row["missing"] == 2
        for row in conflict.json()["detail"]["plan"]["ingredients"]
    )
    assert eggs(desk)["free"] == 0
    # A simultaneous fresh request with a new key still needs duplicate review.
    copies = [basket(day=3, dish_id=4) for _ in range(2)]
    payloads = [{**item, "quote": preview(desk, item)["quote"]} for item in copies]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(book, payloads))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert len(state(desk)["orders"]) == 2


def test_explicit_quantities_and_window(desk):
    for text in ["cancel my 2 brownies tomorrow", "1.5 brownies tomorrow"]:
        result = desk.post("/api/interpret", json={"text": text}).json()
        assert result["question"] and not result["items"]
    result = desk.post("/api/interpret", json={"text": "1 brownie in 8 days"}).json()
    assert result["pickup_date"] is None and result["question"]
    assert (
        desk.post(
            "/api/ingredients", json={"name": "Oil", "unit": "ul", "on_hand": 0.5}
        ).status_code
        == 422
    )
    assert desk.post("/api/preview", json=basket(qty=1.5)).status_code == 422
    assert (
        desk.post("/api/preview", json=basket(notes="call 9876543210")).status_code
        == 422
    )
    assert not state(desk)["orders"]


def test_split_production_checks_both_weeks_and_consumes_by_day(desk, monkeypatch):
    assert desk.put("/api/weekly-capacity/2027-01-25", json={"units": 3}).is_success
    assert desk.put("/api/weekly-capacity/2027-02-01", json={"units": 24}).is_success
    dish = state(desk)["dishes"][0]
    dish_id = dish.pop("id")
    dish.update(lead_days=2, advance_days=2, lag_days=1, prep_units=4)
    dish["recipe"] = [
        {"ingredient_id": eggs(desk)["id"], "amount": 1, "stage": stage_name}
        for stage_name in ("prep", "finish")
    ]
    assert desk.put(f"/api/dishes/{dish_id}", json=dish).is_success
    payload = basket(day=2)
    assert not preview(desk, basket(day=1))["available"]
    assert not preview(desk, payload)["available"]
    assert desk.put("/api/weekly-capacity/2027-01-25", json={"units": 4}).is_success
    assert desk.put("/api/capacity/2027-01-31", json={"units": 0}).is_success
    assert desk.put("/api/capacity/2027-02-01", json={"units": 3}).is_success
    order = place(desk, payload).raise_for_status().json()["order"]
    assert [(row["date"], row["units"]) for row in order["work"]] == [
        ("2027-01-30", 4),
        ("2027-02-01", 2),
    ]
    assert eggs(desk)["days"][:3] == [1, 0, 1]
    endpoint = f"/api/orders/{order['id']}/stage"
    prep = {"action": "prepare", "production_date": "2027-01-30"}
    assert desk.post(endpoint, json=prep).is_success
    assert desk.post(endpoint, json=prep).is_success
    assert eggs(desk)["on_hand"] == 23 and eggs(desk)["held"] == 1
    finish = {"action": "prepare", "production_date": "2027-02-01"}
    assert desk.post(endpoint, json=finish).status_code == 409
    monkeypatch.setattr(api, "today", lambda: START + timedelta(days=2))
    assert (
        desk.post(endpoint, json=finish).raise_for_status().json()["status"]
        == "prepared"
    )
    assert eggs(desk)["on_hand"] == 22 and eggs(desk)["held"] == 0


def test_booking_cannot_spend_later_production_stock(desk):
    desk.post(
        "/api/inventory/adjust",
        json={
            "ingredient_id": eggs(desk)["id"],
            "amount": -22,
            "reason": "Warehouse count",
            "request_key": str(uuid4()),
        },
    ).raise_for_status()
    late = place(desk, basket(day=4)).raise_for_status().json()["order"]
    early = basket(day=1)
    plan = preview(desk, early)
    assert not plan["available"]
    assert "2027-02-03" in plan["reason"]
    assert place(desk, early).status_code == 409
    assert eggs(desk)["days"][4] == 2
    assert [order["id"] for order in state(desk)["orders"]] == [late["id"]]
