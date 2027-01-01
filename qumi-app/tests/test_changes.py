from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from helpers import basket, eggs, place, stage, state
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError

from qumi.db import Reservation, transaction


def update(desk, order, draft, commit=True):
    path = f"/api/orders/{order['id']}"
    data = {**draft, "revision": order["revision"]}
    preview = desk.post(path + "/preview", json=data)
    if not commit or not preview.is_success:
        return preview
    return desk.put(path, json={**data, "quote": preview.json()["quote"]})


def test_inbox_review_identity_and_replay(desk):
    data = {
        "phone": "9876543210",
        "source_id": "wa-1",
        "proposal": {
            "intent": "create",
            "summary_en": "Two cakes",
            "items": [{"dish_id": 1, "quantity": 2}],
        },
    }
    message = desk.post("/api/inbox", json=data).raise_for_status().json()
    assert desk.post("/api/inbox", json=data).json()["replayed"]
    assert (
        desk.post("/api/inbox", json={**data, "phone": "+12025550136"}).status_code
        == 409
    )
    assert (
        desk.post(
            "/api/inbox", json={**data, "proposal": {**data["proposal"], "price": 1}}
        ).status_code
        == 422
    )
    assert not state(desk)["orders"]
    assert "9876543210" not in desk.get("/api/inbox").text
    proposal = basket(inbox_id=message["inbox_id"])
    proposal.pop("phone")
    order = place(desk, proposal).raise_for_status().json()["order"]
    assert order["items"][0]["quantity"] == 1
    assert desk.get("/api/inbox").json() == []
    assert place(desk, basket(day=2)).is_success
    assert (
        len(
            desk.post("/api/orders/lookup", json={"phone": "+91 98765 43210"}).json()[
                "orders"
            ]
        )
        == 2
    )
    assert update(desk, order, basket(phone="+12025550136")).status_code == 404
    data.update(
        source_id="voice-2",
        proposal={"intent": "change", "summary_en": "Switch to vanilla"},
    )
    inbox = desk.post("/api/inbox", json=data).json()["inbox_id"]
    draft = basket(dish_id=2, inbox_id=inbox, revision=1)
    path = f"/api/orders/{order['id']}"
    draft["quote"] = desk.post(path + "/preview", json=draft).json()["quote"]
    saved = desk.put(path, json=draft).raise_for_status().json()
    assert saved["order"]["total_paise"] == 65000 and saved["order"]["revision"] == 2
    assert desk.put(path, json=draft).json()["replayed"]
    assert desk.get(path).json()["history"][0]["previous"]["total_paise"] == 85000
    assert desk.get("/api/inbox").json() == []


def test_scaled_frozen_recipe_and_settlement(desk):
    order = place(desk, basket(day=0, qty=2)).json()["order"]
    pay = f"/api/orders/{order['id']}/payments"
    pid = desk.post(pay, json={"amount_paise": 170000, "request_key": "first"}).json()[
        "id"
    ]
    dish = state(desk)["dishes"][0]
    dish_id = dish.pop("id")
    dish.update(
        price_paise=97000,
        time_units=20,
        recipe=[{"ingredient_id": eggs(desk)["id"], "amount": 9}],
    )
    assert desk.put(f"/api/dishes/{dish_id}", json=dish).is_success
    result = update(desk, order, basket(day=0)).raise_for_status().json()
    reduced = result["order"]
    assert reduced["time_units"] == 6 and reduced["total_paise"] == 85000
    assert reduced["refund_due_paise"] == 85000 and reduced["balance_due_paise"] == 0
    assert eggs(desk)["held"] == 2 and eggs(desk)["on_hand"] == 24
    assert stage(desk, order["id"], "prepare").status_code == 409
    assert desk.post(
        f"/api/payments/{pid}/refunds",
        json={"amount_paise": 85000, "reason": "Decrease", "request_key": "r"},
    ).is_success
    # The extra cake now requires 20 units, exceeding today's remaining 18.
    assert update(desk, reduced, basket(day=0, qty=2)).status_code == 409
    assert desk.put("/api/capacity/2027-01-30", json={"units": 26}).is_success
    bigger = update(desk, reduced, basket(day=0, qty=2)).json()["order"]
    assert bigger["collect_paise"] == 97000 and bigger["time_units"] == 26
    assert eggs(desk)["held"] == 11
    assert bigger["total_paise"] == 182000
    assert desk.post(
        pay, json={"request_key": "extra", "amount_paise": 97000}
    ).is_success
    assert stage(desk, order["id"], "prepare").is_success
    assert update(desk, bigger, basket(day=0)).status_code == 409
    assert stage(desk, order["id"], "cancel").status_code == 409


def test_replacement_checks_stock_slots_and_concurrent_revisions(desk):
    slot = desk.put(
        "/api/capacity-slots",
        json={
            "production_date": "2027-01-31",
            "start_hour": 8,
            "end_hour": 10,
            "units": 6,
        },
    ).json()["id"]
    order = place(desk, basket(slot_id=slot)).json()["order"]
    assert update(desk, order, basket(qty=2)).status_code == 409
    assert desk.post(
        "/api/inventory/adjust",
        json={
            "ingredient_id": eggs(desk)["id"],
            "amount": -22,
            "request_key": str(uuid4()),
            "reason": "count",
        },
    ).is_success
    blocked = update(desk, order, basket(day=2, qty=2))
    assert blocked.status_code == 409 and "Eggs" in blocked.json()["detail"]["message"]
    assert state(desk)["orders"] == [order]
    path = f"/api/orders/{order['id']}"
    drafts = [basket(dish_id=d, revision=1) for d in [2, 3]]
    for draft in drafts:
        draft["quote"] = desk.post(path + "/preview", json=draft).json()["quote"]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda draft: desk.put(path, json=draft), drafts))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert len(desk.get(path).json()["history"]) == 1


def test_failure_during_replacement_restores_every_hold(desk):
    order = place(desk, basket()).json()["order"]
    engine = desk.app.state.engine
    before = state(desk)

    def fail(*args):
        raise IntegrityError("test", {}, Exception("simulated failure"))

    event.listen(Reservation, "before_insert", fail)
    try:
        assert update(desk, order, basket(day=3, qty=2)).status_code == 409
    finally:
        event.remove(Reservation, "before_insert", fail)
    assert state(desk) == before
    with transaction(engine) as db:
        assert (
            db.scalar(
                select(Reservation.amount).where(
                    Reservation.ingredient_id == eggs(desk)["id"]
                )
            )
            == 2
        )
    assert not desk.get(f"/api/orders/{order['id']}").json()["history"]


def test_message_cancellation_and_stale_revision(desk):
    order = place(desk, basket()).json()["order"]
    data = {
        "source_id": "cancel",
        "phone": "9876543210",
        "proposal": {"intent": "cancel", "summary_en": "Cancel cake"},
    }
    message = desk.post("/api/inbox", json=data).json()
    path = f"/api/orders/{order['id']}/stage"
    cancel = (
        desk.post(
            f"/api/inbox/{message['inbox_id']}/draft",
            json={"order_id": order["id"], "revision": 1},
        )
        .raise_for_status()
        .json()
    )
    assert cancel == {
        "inbox_id": message["inbox_id"],
        "action": "cancel",
        "revision": 1,
    }
    assert update(desk, order, basket(day=2)).is_success
    assert desk.post(path, json=cancel).status_code == 409
    cancel["revision"] = 2
    assert desk.post(path, json=cancel).json()["status"] == "cancelled"
    assert desk.post(path, json=cancel).is_success
    assert not desk.get("/api/inbox").json() and eggs(desk)["held"] == 0


def test_newest_units_removed_first_across_menu_revisions(desk):
    order = place(desk, basket(day=3)).json()["order"]
    dish = state(desk)["dishes"][0]
    dish_id = dish.pop("id")
    dish.update(
        price_paise=97000,
        time_units=4,
        prep_units=2,
        advance_days=2,
        lag_days=1,
        recipe=[{"ingredient_id": eggs(desk)["id"], "amount": 3, "stage": "prep"}],
    )
    assert desk.put(f"/api/dishes/{dish_id}", json=dish).is_success
    increased = (
        update(desk, order, basket(day=3, qty=3)).raise_for_status().json()["order"]
    )
    assert increased["total_paise"] == 279000 and increased["time_units"] == 14
    assert eggs(desk)["days"][2:4] == [6, 2]
    assert [b["quantity"] for b in increased["items"][0]["batches"]] == [1, 2]
    draft = basket(day=3, qty=4, revision=2)
    path = f"/api/orders/{order['id']}"
    quote = desk.post(path + "/preview", json=draft).json()["quote"]
    dish.update(version=2, price_paise=100000, time_units=5)
    assert desk.put(f"/api/dishes/{dish_id}", json=dish).is_success
    assert desk.put(path, json={**draft, "quote": quote}).status_code == 409
    fourth = update(desk, increased, basket(day=3, qty=4)).json()["order"]
    assert fourth["total_paise"] == 379000 and fourth["time_units"] == 19
    reduced = update(desk, fourth, basket(day=3, qty=2)).json()["order"]
    assert reduced["total_paise"] == 182000 and reduced["time_units"] == 10
    assert eggs(desk)["days"][2:4] == [3, 2]
    moved = update(desk, reduced, basket(day=4, qty=2)).json()["order"]
    assert moved["total_paise"] == 182000 and eggs(desk)["days"][2:5] == [0, 3, 2]
    single = update(desk, moved, basket(day=4)).json()["order"]
    assert single["total_paise"] == 85000 and eggs(desk)["held"] == 2


def test_existing_orders_without_batch_json_preserve_old_terms(desk):
    from qumi.db import OrderLine

    order = place(desk, basket(qty=2)).json()["order"]
    with transaction(desk.app.state.engine, write=True) as db:
        db.get(OrderLine, (order["id"], 1)).batches = None
    dish = state(desk)["dishes"][0]
    dish_id = dish.pop("id")
    dish.update(
        price_paise=99000,
        time_units=3,
        recipe=[{"ingredient_id": eggs(desk)["id"], "amount": 4}],
    )
    assert desk.put(f"/api/dishes/{dish_id}", json=dish).is_success
    updated = update(desk, order, basket(qty=3)).json()["order"]
    assert updated["total_paise"] == 269000 and updated["time_units"] == 15
    assert eggs(desk)["held"] == 8
