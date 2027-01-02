import json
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


@pytest.mark.parametrize(
    "language,source",
    [
        ("en", "Two classic brownies for pickup on 2030-05-07 at 5 pm."),
        ("hi", "2030-05-07 को शाम 5 बजे 2 ब्राउनी चाहिए।"),
        ("hi-Latn", "2030-05-07 ko shaam 5 baje 2 brownies chahiye"),
        ("kn", "2030-05-07 ರಂದು ಸಂಜೆ 5 ಗಂಟೆಗೆ 2 ಬ್ರೌನಿಗಳು ಬೇಕು"),
        ("ta", "2030-05-07 அன்று மாலை 5 மணிக்கு 2 பிரவுனிகள் வேண்டும்"),
        ("te", "2030-05-07 సాయంత్రం 5 గంటలకు 2 బ్రౌనీలు కావాలి"),
    ],
)
def test_pickup_context_and_owner_gate(shop, monkeypatch, language, source):
    class Provider:
        def generate(self, prompt, transcript, schema):
            assert transcript == source
            context = json.loads(prompt.split("Catalogue and date context: ")[1])
            assert context["resolved_pickup_ist"] == "2030-05-07T17:00"
            brownie = next(
                d for d in context["dishes"] if d["name"] == "Classic brownie"
            )
            return json.dumps({
                "intent": "create",
                "summary_en": "Brownies",
                "pickup_date": "2030-05-07",
                "items": [{"op": "set", "dish_id": brownie["dish_id"], "quantity": 2}],
            })

    monkeypatch.setattr(qumi_bridge, "with_provider", lambda call: call(Provider(), 1))
    response = shop.post(
        "/api/qumi/messages",
        json={
            "customer": "Audit", "source": source,
            "language": language, "import_key": str(uuid4()),
        },
    )
    draft = response.raise_for_status().json()
    assert (draft["sku"], draft["quantity"], draft["pickup"]) == (
        "brownie", 2, "2030-05-07T17:00"
    )
    assert decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


def test_item_count_is_not_a_pickup_hour(shop):
    menu = shop.get("/api/catalog").raise_for_status().json()
    brownie = next(d["dish_id"] for d in menu["dishes"] if d["name"] == "Classic brownie")
    draft = send(
        shop,
        "kal evening 2 brownies",
        {"intent": "create", "items": [{"op": "set", "dish_id": brownie, "quantity": 2}]},
    )
    assert draft["quantity"] == 2 and draft["pickup"] is None
    assert draft["clarification_code"] == "CLARIFICATION_REQUIRED"
    assert decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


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


def test_confirmation_is_read_only_even_with_an_untrusted_proposal(shop, monkeypatch):
    dish = next(d for d in shop.get("/api/catalog").json()["dishes"] if "1.5 kg" in d["name"])
    create = {"intent": "create", "items": [{"op": "set", "dish_id": dish["dish_id"], "quantity": 1}]}
    order = approve(shop, send(shop, "1.5 kg eggless chocolate cake 2 January 2030 at 5 pm", create))
    before = shop.get("/api/bakery").json()
    monkeypatch.setattr(qumi_bridge, "with_provider", lambda call: pytest.fail("Unexpected extraction"))
    message = {
        "customer": "Audit", "thread_id": order["thread_id"], "import_key": str(uuid4()),
        "source": "Didi mera existing 1.5 kg eggless chocolate cake order 2 January 2030 evening 5 PM "
                  "ke liye confirmed hai na? Koi change nahi karna hai, bas confirmation chahiye.",
    }
    assert shop.post("/api/qumi/messages", json={**message, "proposal": create}).status_code == 422
    draft = shop.post("/api/qumi/messages", json=message).raise_for_status().json()
    assert draft["intent"] == "enquiry"
    assert draft["matched_order"]["id"] == order["id"]
    assert "17:00 IST" in draft["reply_draft"]
    assert decide(shop, draft).status_code == 422
    assert save(shop, draft).status_code == 422
    for source in ("What is my order status?", "How much do I owe?", "Is my order ready?"):
        reply = shop.post("/api/qumi/messages", json={
            **message, "source": source, "import_key": str(uuid4()),
        }).raise_for_status().json()
        assert reply["intent"] == "enquiry" and reply["target_id"] == order["id"]
    after = shop.get("/api/bakery").json()
    for key in ("orders", "stock", "history"):
        assert before[key] == after[key]


def test_catalogue_queries_use_live_stock_and_price(shop):
    before = shop.get("/api/bakery").json()
    product = next(p for p in before["catalogue"] if p["sku"] == "brownie")
    for source, expected in [
        ("What is the price of Classic brownie?", "₹80"),
        ("Are Classic brownies available?", str(product["available_units"])),
        ("Are brownies available?", "variant"),
    ]:
        reply = shop.post("/api/qumi/messages", json={
            "customer": "Audit", "source": source, "import_key": str(uuid4()),
        }).raise_for_status().json()
        assert reply["intent"] == "enquiry" and expected in reply["reply_draft"]
        assert decide(shop, reply).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []
