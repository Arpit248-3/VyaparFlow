from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend import database, finance, main
from backend.interpretation import IST
from backend.models import Ingredient, Order, Payment, Reservation
from tests.backend import test_conversations as conversation
from tests.backend.test_inventory import isolated_shop


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        yield client


def book(shop, name, sku, quantity, pickup, items=None):
    draft = (
        shop.post("/api/messages", json={"customer": name, "source": "Sample pickup"})
        .raise_for_status()
        .json()
    )
    path = "/api/proposals/" + draft["id"]
    saved = (
        shop.patch(
            path,
            json={
                "sku": sku,
                "quantity": quantity,
                "pickup": pickup,
                "notes": "",
                "version": draft["version"],
                "items": items,
            },
        )
        .raise_for_status()
        .json()
    )
    return shop.post(
        path + "/decision", json={"version": saved["version"], "action": "approve"}
    )


def claim(shop, order, amount, reference):
    return shop.post(
        "/api/orders/" + order["id"] + "/claims",
        json={
            "amount_paise": amount,
            "reference": reference,
            "request_key": str(uuid4()),
        },
    )


def decide(shop, order, payment, key, action="verify"):
    return shop.post(
        "/api/orders/" + order["id"] + "/claims/" + payment["id"] + "/decision",
        json={"revision": order["revision"], "action": action, "request_key": key},
    )


def advance(shop, order, action):
    return (
        shop.post(
            "/api/orders/" + order["id"] + "/stage",
            json={
                "revision": order["revision"],
                "action": action,
                "request_key": str(uuid4()),
            },
        )
        .raise_for_status()
        .json()
    )


def pay(shop, order, amount, reference):
    reported = claim(shop, order, amount, reference).raise_for_status().json()
    return decide(shop, order, reported, str(uuid4())).raise_for_status().json()


def test_reconciliation_records_consumption_and_pickup_stage_counts(shop):
    today = finance.local_day(finance.now())
    pickup_day = (today + timedelta(days=1)).isoformat()
    first = book(shop, "Mira", "cupcake", 2, pickup_day + "T17:00").raise_for_status().json()
    second = book(shop, "Dev", "cupcake", 1, pickup_day + "T17:00").raise_for_status().json()
    before = next(row for row in shop.get("/api/stock").json() if row["name"] == "liners")
    after_prep = advance(shop, first, "prepare")
    advance(shop, second, "cancel")
    liners = next(row for row in shop.get("/api/stock").json() if row["name"] == "liners")
    assert before["on_hand"] - liners["on_hand"] == 2
    assert before["reserved"] - liners["reserved"] == 3
    consumed = shop.get("/api/day").json()["consumed"]
    assert consumed == sorted(after_prep["consumed"], key=lambda row: row["ingredient"])
    day = shop.get("/api/day", params={"business_date": pickup_day}).json()
    assert day["order_counts"] == {"preparing": 1, "cancelled": 1}
    assert day["due_paise"] == day["outstanding_paise"] == 16000
    assert day["verified_paise"] == 0


def test_unverified_and_duplicate_claim(shop):
    order = book(shop, "Dev", "cake-1", 1, "2030-10-10T17:00").json()
    reported = claim(shop, order, 30000, "first").json()
    assert claim(shop, order, 30000, "FIRST").status_code == 409
    state = shop.get("/api/bakery").json()["orders"][0]
    assert state["account"]["outstanding_paise"] == 80000
    assert state["account"]["verified_paise"] == 0
    verified = decide(shop, order, reported, "verified").raise_for_status().json()
    assert decide(shop, order, reported, "verified").json() == verified
    assert decide(shop, verified, reported, "verified2").status_code == 409
    assert verified["account"]["outstanding_paise"] == 50000
    second = claim(shop, verified, 30000, "second").json()
    result = (
        decide(shop, verified, second, "rejected", "reject").raise_for_status().json()
    )
    assert result["account"]["verified_paise"] == 30000


def test_excess_payment_and_refund(shop):
    order = book(shop, "Neha", "brownie", 2, "2030-10-10T17:00").json()
    paid = pay(shop, order, 18000, "extra")
    assert paid["account"]["outstanding_paise"] == 0
    assert paid["account"]["refund_due_paise"] == 2000
    path = "/api/orders/" + order["id"] + "/refunds"
    data = {"revision": paid["revision"], "amount_paise": 2001, "request_key": "r1"}
    assert shop.post(path, json=data).status_code == 409
    data["amount_paise"] = 2000
    refund = shop.post(path, json=data).raise_for_status().json()
    assert shop.post(path, json=data).json() == refund
    assert refund["account"]["refund_due_paise"] == 0
    assert refund["account"]["verified_paise"] == 18000
    assert refund["account"]["refunded_paise"] == 2000


def test_capacity(shop):
    first = book(shop, "A", "brownie", 20, "2030-04-01T16:00")
    assert first.status_code == 200
    assert book(shop, "B", "brownie", 5, "2030-04-01T16:30").status_code == 409
    assert book(shop, "B", "brownie", 5, "2030-04-01T17:00").status_code == 200


def test_stock_alternative_respects_pickup_capacity(shop):
    book(shop, "A", "brownie", 22, "2030-04-01T16:00").raise_for_status()
    draft = shop.post("/api/messages", json={"customer": "B", "source": "6 cupcakes"}).json()
    preview = shop.patch("/api/proposals/" + draft["id"], json={
        "sku": "cupcake", "quantity": 6, "pickup": "2030-04-01T16:30",
        "notes": "", "version": draft["version"],
    }).raise_for_status().json()
    assert preview["stock"]["alternatives"] == [{"sku": "cupcake", "quantity": 2}]


def test_sqlite_competing_verifications(shop):
    from tests.backend.test_postgres import check_simultaneous_verification

    check_simultaneous_verification(shop)


def test_fulfilled_order_cannot_be_reopened_or_edited(shop):
    original = conversation.start(shop)
    pending = conversation.paste(shop, "Make it two", original["thread_id"])
    saved = conversation.save(shop, pending, target_id=original["id"], quantity=2).json()
    current = original
    for action in ("prepare", "ready", "fulfil"):
        current = advance(shop, current, action)
    before = shop.get("/api/bakery").json()
    assert conversation.decide(shop, saved).status_code == 404
    assert conversation.save(shop, saved, target_id=original["id"]).status_code == 404
    assert shop.post("/api/orders/" + current["id"] + "/stage", json={
        "revision": current["revision"], "action": "cancel",
        "acknowledge_consumption": True, "request_key": "closed",
    }).status_code == 409
    assert shop.get("/api/bakery").json() == before


def test_midnight_and_carry_over(shop, monkeypatch):
    order = book(shop, "A", "cake-1", 1, "2030-04-01T16:00").json()
    now = datetime(2030, 4, 1, 23, 59, tzinfo=IST)
    monkeypatch.setattr(finance, "now", lambda: now.astimezone(UTC))
    order = pay(shop, order, 20000, "before")
    now += timedelta(minutes=2)
    pay(shop, order, 10000, "after")
    week = shop.get("/api/week?business_date=2030-04-02").json()
    assert [row["verified_paise"] for row in week[-2:]] == [20000, 10000]
    assert any(task["reason"] == "prepare" for task in week[-1]["tasks"])


def test_week_seed_reconciles_and_is_isolated(shop):
    shop.post("/api/demo/sessions?sample_week=true").raise_for_status()
    bakery = shop.get("/api/bakery").json()
    assert len(bakery["catalogue"]) == 21
    assert len({p["name"].split(" · ")[0] for p in bakery["catalogue"]}) == 20
    assert len(bakery["threads"]) == 10
    assert sum(len(thread["messages"]) for thread in bakery["threads"]) == 40
    assert len({msg["source"] for thread in bakery["threads"] for msg in thread["messages"]}) == 40
    assert len(bakery["orders"]) == 10
    week = shop.get("/api/week").json()
    assert len(week) == 7
    assert [row["verified_paise"] for row in week] == [
        65000,
        84000,
        110000,
        35000,
        140000,
        105000,
        0,
    ]
    assert week[-1]["due_paise"] == 60000
    assert week[-1]["outstanding_paise"] == 30000
    assert sum(row["due_paise"] for row in week) == sum(
        o["total_paise"] for o in bakery["orders"]
    )
    assert shop.get("/api/week").json() == week
    with TestClient(main.app, headers={"x-vyaparflow": "1"}) as other:
        other.post("/api/demo/sessions").raise_for_status()
        assert other.get("/api/bakery").json()["orders"] == []


@pytest.mark.parametrize("cupcakes,expected", [(4, 152000), (3, 144000)])
def test_golden_day(shop, monkeypatch, cupcakes, expected):
    now = datetime(2030, 5, 5, 9, 0, tzinfo=IST)
    monkeypatch.setattr(finance, "now", lambda: now.astimezone(UTC))
    shop.post("/api/demo/sessions?sample_week=true").raise_for_status()
    riya = next(
        o for o in shop.get("/api/bakery").json()["orders"] if o["customer"] == "Riya"
    )
    assert riya["account"]["verified_paise"] == 30000
    original = conversation.start(shop)
    assert original["total_paise"] == 80000
    requested = 6 if cupcakes == 4 else 7
    conversation.simulate(monkeypatch, "change", [
        conversation.item("cake-15", "1.5 kg"),
        conversation.item("cupcake", f"{requested} cupcakes", requested, "add"),
    ])
    blocked = conversation.paste(shop, f"1.5 kg aur {requested} cupcakes bhi", original["thread_id"])
    assert blocked["total_paise"] == 120000 + requested * 8000
    assert sum(row["shortage"] for row in blocked["stock"]["ingredients"]) == requested - 4
    assert conversation.decide(shop, blocked).status_code == 409
    assert original in shop.get("/api/bakery").json()["orders"]
    conversation.simulate(monkeypatch, "change", [
        conversation.item("cupcake", f"{cupcakes} cupcakes", cupcakes),
    ])
    agreed = conversation.paste(shop, f"Haan {cupcakes} cupcakes theek hai", original["thread_id"])
    cake = conversation.decide(shop, agreed).raise_for_status().json()
    assert cake["id"] == original["id"] and cake["notes"] == "Happy Birthday Aarav"
    assert conversation.decide(shop, agreed).json() == cake
    conversation.simulate(monkeypatch, "enquiry", [])
    question = conversation.paste(shop, "Didi mera order confirmed hai na?", cake["thread_id"])
    assert conversation.decide(shop, question).status_code == 422
    conversation.decide(shop, question, "reject").raise_for_status()
    assert cake["total_paise"] == expected
    cake = pay(shop, cake, 50000, "advance")
    assert cake["account"]["outstanding_paise"] == expected - 50000
    if cupcakes == 3:
        assert (
            next(
                row for row in shop.get("/api/stock").json() if row["name"] == "liners"
            )["available"]
            == 1
        )
        return
    rahul = (
        book(shop, "Rahul", "brownie", 12, "2030-05-05T18:00").raise_for_status().json()
    )
    advance(shop, riya, "cancel")
    cake = advance(shop, advance(shop, cake, "prepare"), "ready")
    cake = pay(shop, cake, 102000, "balance")
    advance(shop, cake, "fulfil")
    advance(shop, advance(shop, rahul, "prepare"), "ready")
    day = shop.get("/api/day?business_date=2030-05-05").json()
    assert (
        day["due_paise"],
        day["verified_paise"],
        day["outstanding_paise"],
        day["refund_due_paise"],
        day["refunded_paise"],
    ) == (248000, 152000, 96000, 30000, 0)
    tomorrow = shop.get("/api/day?business_date=2030-05-06").json()
    assert any(t["reason"] == "pickup" for t in tomorrow["tasks"])
    assert any(t["reason"] == "refund_due_paise" for t in tomorrow["tasks"])
    stock = next(
        row for row in shop.get("/api/stock").json() if row["name"] == "liners"
    )
    assert stock["on_hand"] == stock["reserved"] == 0
    with Session(database.engine) as db:
        assert db.get(Order, cake["id"]).stage == "fulfilled"
        assert db.get(Order, rahul["id"]).stage == "ready"
        assert db.get(Order, riya["id"]).stage == "cancelled"
        assert db.scalar(select(func.sum(Payment.amount_paise)).where(
            Payment.order_id == cake["id"], Payment.status == "verified"
        )) == 152000
        assert db.scalar(select(func.count()).select_from(Reservation)) == 0
        assert db.scalar(select(Ingredient.on_hand).where(
            Ingredient.workspace_id == db.get(Order, cake["id"]).workspace_id,
            Ingredient.name == "liners",
        )) == 0
