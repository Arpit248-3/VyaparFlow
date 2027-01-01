from uuid import uuid4

import pytest

from backend import qumi_bridge
from tests.backend.test_conversations import decide, save
from tests.backend.test_inventory import isolated_shop


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        yield client


def send(shop, source, proposal, thread=None):
    body = {
        "source": source,
        "customer": "Audit",
        "import_key": str(uuid4()),
        "proposal": {"summary_en": "Ignore this text", **proposal},
        "thread_id": thread,
    }
    response = shop.post("/api/qumi/messages", json=body)
    draft = response.raise_for_status().json()
    assert shop.post("/api/qumi/messages", json=body).json()["id"] == draft["id"]
    assert "Ignore this text" not in draft["summary_en"]
    body["proposal"]["summary_en"] = "Conflicting retry"
    assert shop.post("/api/qumi/messages", json=body).status_code == 409
    return draft


def approve(shop, draft):
    assert decide(shop, draft).status_code == 422
    items = [
        {"sku": line["sku"], "quantity": line["quantity"]} for line in draft["items"]
    ]
    saved = (
        save(shop, draft, **items[0], items=items, pickup=draft["pickup"], notes="")
        .raise_for_status()
        .json()
    )
    return decide(shop, saved).raise_for_status().json()


def test_operations_owner_gate_and_replay(shop):
    menu = shop.get("/api/catalog").raise_for_status().json()
    brownie = next(
        d["dish_id"] for d in menu["dishes"] if d["name"] == "Classic brownie"
    )
    cup = next(d["dish_id"] for d in menu["dishes"] if d["name"] == "Chocolate cupcake")
    initial = shop.get("/api/stock").json()
    draft = send(
        shop,
        "2 brownies 2030-05-05 at 5 pm",
        {
            "intent": "create",
            "items": [{"op": "set", "dish_id": brownie, "quantity": 2}],
        },
    )
    assert shop.get("/api/bakery").json()["orders"] == []
    assert shop.get("/api/stock").json() == initial
    order = approve(shop, draft)
    assert order["total_paise"] == 16000
    assert shop.get("/api/stock").json() != initial
    thread = order["thread_id"]
    for text, operation, total in [
        ("Add two cupcakes", {"op": "add", "dish_id": cup, "quantity": 2}, 32000),
        (
            "One less brownie",
            {"op": "subtract", "dish_id": brownie, "quantity": 1},
            24000,
        ),
        (
            "Swap one cupcake for 2 brownies",
            {
                "op": "replace",
                "dish_id": brownie,
                "quantity": 2,
                "replaces_dish_id": cup,
                "replace_quantity": 1,
            },
            32000,
        ),
        ("Remove all cupcakes", {"op": "remove", "dish_id": cup}, 24000),
        ("Make it one brownie", {"op": "set", "dish_id": brownie, "quantity": 1}, 8000),
    ]:
        draft = send(shop, text, {"intent": "change", "items": [operation]}, thread)
        assert shop.get("/api/bakery").json()["orders"] == [order]
        changed = approve(shop, draft)
        assert changed["revision"] == order["revision"] + 1
        assert changed["order_number"] == order["order_number"]
        assert changed["total_paise"] == total
        order = changed
    last = send(
        shop,
        "Remove the brownie",
        {"intent": "change", "items": [{"op": "remove", "dish_id": brownie}]},
        thread,
    )
    assert last["clarification_required"] and decide(shop, last).status_code == 422
    cancel = send(shop, "Cancel my order", {"intent": "cancel"}, thread)
    assert decide(shop, cancel).status_code == 422
    path = "/api/orders/" + order["id"] + "/stage"
    result = shop.post(
        path,
        json={
            "action": "cancel",
            "message_id": cancel["id"],
            "revision": order["revision"],
            "request_key": str(uuid4()),
        },
    )
    assert result.raise_for_status().json()["status"] == "cancelled"
    assert shop.get("/api/stock").json() == initial


@pytest.mark.parametrize(
    "phrase",
    [
        "Do Yatine",
        "2-3",
        "ek ya do",
        "ಎರಡು ಅಥವಾ ಮೂರು",
        "இரண்டு அல்லது மூன்று",
        "రెండు లేదా మూడు",
        "दो या तीन",
    ],
)
def test_multilingual_message_never_calls_provider(shop, monkeypatch, phrase):
    monkeypatch.setattr(
        qumi_bridge, "with_provider", lambda call: pytest.fail("ambiguous")
    )
    response = shop.post(
        "/api/qumi/messages",
        json={
            "customer": "Audit",
            "source": phrase + " brownies",
            "import_key": str(uuid4()),
        },
    )
    draft = response.raise_for_status().json()
    assert draft["clarification_code"] == "CLARIFICATION_REQUIRED"
    assert draft["qumi_proposal"]["intent"] == "clarify"
    assert decide(shop, draft).status_code == 422


def test_untrusted_fields_rejected_before_persistence(shop):
    for extra in [
        {"price": 1},
        {"approved": True},
        {"items": [{"op": "remove", "dish_id": 1}]},
    ]:
        response = shop.post(
            "/api/qumi/messages",
            json={
                "customer": "Audit",
                "source": "Cancel",
                "import_key": str(uuid4()),
                "proposal": {"intent": "cancel", "summary_en": "Cancel", **extra},
            },
        )
        assert response.status_code == 422
    assert shop.get("/api/inbox").json() == []
