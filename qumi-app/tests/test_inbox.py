import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException
from helpers import basket, eggs, place, state
from pydantic import ValidationError

from qumi.inbox import Proposal, apply_items

CAKES = [{"dish_id": 1, "quantity": 2}, {"dish_id": 2, "quantity": 1}]


def proposal(**fields):
    return {"intent": "change", "summary_en": "Adjust my cakes", "items": [], **fields}


def envelope(**fields):
    return {
        "phone": "9876543210",
        "source_id": "wa:voice-47",
        "proposal": proposal(**fields),
    }


@pytest.mark.parametrize(
    "operation,expected",
    [
        ({"op": "add", "dish_id": 1, "quantity": 1}, {1: 3, 2: 1}),
        ({"op": "add", "dish_id": 3, "quantity": 2}, {1: 2, 2: 1, 3: 2}),
        ({"op": "subtract", "dish_id": 1, "quantity": 1}, {1: 1, 2: 1}),
        ({"op": "subtract", "dish_id": 1, "quantity": 2}, {2: 1}),
        ({"op": "remove", "dish_id": 1}, {2: 1}),
        ({"op": "set", "dish_id": 1, "quantity": 1}, {1: 1, 2: 1}),
        ({"op": "replace", "dish_id": 2, "replaces_dish_id": 1, "quantity": 2}, {2: 3}),
        (
            {
                "op": "replace",
                "dish_id": 2,
                "replaces_dish_id": 1,
                "quantity": 1,
                "replace_quantity": 1,
            },
            {1: 1, 2: 2},
        ),
        ({"dish_id": 3, "replaces_dish_id": 1, "quantity": 2}, {2: 1, 3: 2}),
        ({"dish_id": 2, "quantity": 0}, {1: 2}),
    ],
)
def test_patch_operations(operation, expected):
    parsed = Proposal.model_validate(proposal(items=[operation]))
    actual = apply_items(parsed.items, CAKES)
    assert {line["dish_id"]: line["quantity"] for line in actual} == expected


@pytest.mark.parametrize(
    "fields",
    [
        {"intent": "create", "items": []},
        {"intent": "cancel", "items": CAKES},
        {
            "intent": "create",
            "items": [{"op": "subtract", "dish_id": 1, "quantity": 1}],
        },
        {"intent": "clarify"},
        {"question": "Which cake?"},
        {"slot_id": 1, "clear_slot": True},
        {"pickup_date": 1700000000},
        {"items": [{"dish_id": 1, "quantity": True}]},
        {"items": [{"dish_id": 1, "quantity": 1.5}]},
        {"items": [{"dish_id": 1, "quantity": -1}]},
        {"items": [{"dish_id": 1, "quantity": 1000}]},
        {"items": [{"dish_id": 1, "op": "remove", "quantity": 1}]},
        {"items": [{"dish_id": 1, "op": "set", "quantity": 0}]},
        {
            "items": [
                {"dish_id": 1, "op": "replace", "replaces_dish_id": 1, "quantity": 2}
            ]
        },
        {
            "items": [
                *CAKES,
                {"dish_id": 3, "op": "replace", "replaces_dish_id": 1, "quantity": 1},
            ]
        },
        {"items": CAKES * 2},
        {"items": [{"dish_id": None, "quantity": 1}]},
        {"items": [{"dish_id": 1, "quantity": 1, "price_paise": 1}]},
        {"summary_en": "Call 9876543210"},
        {"request_key": str(uuid4())},
    ],
)
def test_invalid_proposal(fields):
    with pytest.raises(ValidationError):
        Proposal.model_validate(proposal(**fields))


@pytest.mark.parametrize(
    "operation",
    [
        {"dish_id": 1, "op": "subtract", "quantity": 3},
        {"dish_id": 2, "op": "remove"},
        {"dish_id": 1, "op": "remove"},
        {"dish_id": 1, "op": "add", "quantity": 999},
        {
            "dish_id": 2,
            "op": "replace",
            "replaces_dish_id": 1,
            "replace_quantity": 3,
            "quantity": 2,
        },
    ],
)
def test_unsafe_edits_require_review(operation):
    parsed = Proposal.model_validate(proposal(items=[operation]))
    with pytest.raises(HTTPException) as error:
        apply_items(parsed.items, CAKES[:1])
    assert error.value.status_code in (409, 422)


def test_retry_delivery_and_owner_approval(desk):
    order = place(desk, basket(qty=2, notes="Happy birthday")).json()["order"]
    data = envelope(
        order_id=order["id"],
        items=[
            {"op": "subtract", "dish_id": 1, "quantity": 1},
            {"op": "add", "dish_id": 3, "quantity": 2},
        ],
    )

    def send(_):
        return desk.post("/api/inbox", json=data).raise_for_status().json()

    with ThreadPoolExecutor(3) as pool:
        result = list(pool.map(send, range(3)))
    assert sum(r["replayed"] for r in result) == 2
    inbox = result[0]["inbox_id"]
    data["proposal"]["items"].reverse()
    assert send(None)["replayed"]
    assert len(desk.get("/api/inbox").json()) == 1
    path = f"/api/inbox/{inbox}/draft"
    target = {"order_id": order["id"], "revision": 1}
    assert desk.post(path, json={}).status_code == 422
    assert desk.post(path, json={**target, "revision": 2}).status_code == 409
    assert desk.post(path, json={**target, "order_id": 42}).status_code == 409
    draft = desk.post(path, json=target).raise_for_status().json()
    assert draft == desk.post(path, json=target).json()
    assert draft["items"] == [
        {"dish_id": 1, "quantity": 1},
        {"dish_id": 3, "quantity": 2},
    ]
    assert draft["notes"] == "Happy birthday"
    assert state(desk)["orders"] == [order]
    draft["request_key"] = str(uuid4())
    endpoint = f"/api/orders/{order['id']}"
    draft["quote"] = desk.post(endpoint + "/preview", json=draft).json()["quote"]

    def confirm(_):
        return desk.put(endpoint, json=draft).raise_for_status().json()

    with ThreadPoolExecutor(3) as pool:
        saved = list(pool.map(confirm, range(3)))
    assert sum(r["replayed"] for r in saved) == 2
    assert eggs(desk)["held"] == 2
    assert send(None)["replayed"] and not desk.get("/api/inbox").json()
    assert desk.post(path, json=target).status_code == 409
    assert desk.put(endpoint, json={**draft, "notes": "different"}).status_code == 409
    assert desk.put(endpoint, json={**draft, "request_key": str(uuid4())}).json()[
        "replayed"
    ]
    assert len(desk.get(endpoint).json()["history"]) == 1
    data["proposal"]["items"][0]["quantity"] = 4
    assert desk.post("/api/inbox", json=data).status_code == 409


def test_new_order_clarification_and_dismissal(desk):
    data = envelope(intent="create", name="Mira", pickup_date="2027-01-31", items=CAKES)
    inbox = desk.post("/api/inbox", json=data).json()["inbox_id"]
    draft = desk.post(f"/api/inbox/{inbox}/draft", json={}).json()
    assert draft["items"] == CAKES and not state(desk)["orders"]
    draft["request_key"] = str(uuid4())
    order = place(desk, draft).json()["order"]
    assert order["total_paise"] == 235000
    assert desk.post(f"/api/inbox/{inbox}/dismiss").status_code == 409
    ambiguous = envelope(intent="clarify", question="Which cake?")
    ambiguous["source_id"] = "wa:voice-48"
    inbox = desk.post("/api/inbox", json=ambiguous).json()["inbox_id"]
    assert desk.post(f"/api/inbox/{inbox}/draft", json={}).status_code == 409
    assert desk.post(f"/api/inbox/{inbox}/dismiss").is_success
    assert desk.post("/api/inbox", json=ambiguous).json()["replayed"]
    assert not desk.get("/api/inbox").json()


def test_date_notes_and_slot_edits(desk):
    slot = desk.put(
        "/api/capacity-slots",
        json={
            "production_date": "2027-01-31",
            "start_hour": 9,
            "end_hour": 12,
            "units": 6,
        },
    ).json()["id"]
    order = place(desk, basket(slot_id=slot, notes="Mira")).json()["order"]
    for changes, expected in [
        ({"notes": ""}, slot),
        ({"clear_slot": True}, None),
        ({"pickup_date": "2027-02-01"}, None),
    ]:
        data = envelope(**changes)
        data["source_id"] = str(uuid4())
        inbox = desk.post("/api/inbox", json=data).json()["inbox_id"]
        draft = desk.post(
            f"/api/inbox/{inbox}/draft", json={"order_id": order["id"], "revision": 1}
        ).json()
        assert draft["items"] == [{"dish_id": 1, "quantity": 1}]
        assert draft["slot_id"] == expected
        assert draft["notes"] == changes.get("notes", "Mira")
        assert draft["pickup_date"] == changes.get("pickup_date", "2027-01-31")


def test_channel_examples_through_http(desk):
    examples = Path(__file__).parents[1] / "docs" / "inbox-examples.json"
    messages = json.loads(examples.read_text(encoding="utf-8"))
    for data in messages:
        first = desk.post("/api/inbox", json=data).raise_for_status().json()
        assert not first["replayed"]
        replay = desk.post("/api/inbox", json=data).raise_for_status().json()
        assert replay == {"inbox_id": first["inbox_id"], "replayed": True}
    assert len(desk.get("/api/inbox").json()) == len(messages)
    assert not state(desk)["orders"]


def test_voice_review_replay_preserves_approved_change(desk):
    order = place(desk, basket(qty=2)).raise_for_status().json()["order"]
    request = envelope(
        order_id=order["id"], items=[{"op": "subtract", "dish_id": 1, "quantity": 1}]
    )
    metadata = {key: request[key] for key in ("phone", "source_id")}
    metadata["review_digest"] = "a" * 64
    assert desk.post("/api/inbox/review-status", json=metadata).json() is None
    queued = (
        desk.post("/api/inbox", json={**request, **metadata}).raise_for_status().json()
    )
    inbox = queued["inbox_id"]
    # A concurrent extraction may produce a different summary for the same review.
    request["proposal"]["summary_en"] = "One fewer cake"
    assert desk.post("/api/inbox", json={**request, **metadata}).json() == {
        "inbox_id": inbox,
        "replayed": True,
    }
    assert state(desk)["orders"] == [order]
    draft = (
        desk.post(
            f"/api/inbox/{inbox}/draft", json={"order_id": order["id"], "revision": 1}
        )
        .raise_for_status()
        .json()
    )
    draft["request_key"] = str(uuid4())
    path = f"/api/orders/{order['id']}"
    draft["quote"] = (
        desk.post(path + "/preview", json=draft).raise_for_status().json()["quote"]
    )
    saved = desk.put(path, json=draft).raise_for_status().json()["order"]
    assert saved["items"][0]["quantity"] == 1 and saved["revision"] == 2
    assert desk.post("/api/inbox/review-status", json=metadata).json() == {
        "inbox_id": inbox,
        "replayed": True,
    }
    assert (
        desk.post(
            "/api/inbox/review-status", json={**metadata, "review_digest": "b" * 64}
        ).status_code
        == 409
    )
    assert (
        desk.post(
            "/api/inbox/review-status", json={**metadata, "phone": "+12025550136"}
        ).status_code
        == 409
    )
    assert not desk.get("/api/inbox").json()
