from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend import database, main, orders
from backend.config import settings
from backend.conversations import Conversation


@pytest.fixture
def shop(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'conversations.db'}"
    monkeypatch.setattr(settings, "database_url", SecretStr(url))
    monkeypatch.setattr(settings, "migration_database_url", None)
    monkeypatch.setattr(settings, "gemini_api_key", None)
    engine = database.make_engine(url)
    monkeypatch.setattr(database, "engine", engine)
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(main.app, headers={"x-vyaparflow": "1"}) as client:
        client.post("/api/demo/sessions").raise_for_status()
        yield client
    engine.dispose()


def paste(shop, source, thread=None, key=None):
    response = shop.post(
        "/api/messages",
        json={
            "customer": "Ananya",
            "source": source,
            "thread_id": thread,
            "import_key": key or str(uuid4()),
        },
    )
    return response.raise_for_status().json()


def decide(shop, draft, action="approve"):
    return shop.post(
        "/api/proposals/" + draft["id"] + "/decision",
        json={"version": draft["version"], "action": action},
    )


def save(shop, draft, **kwargs):
    return shop.patch(
        "/api/proposals/" + draft["id"],
        json={
            "sku": "cake-1",
            "quantity": 1,
            "notes": "Happy Birthday Aarav",
            "pickup": "2030-05-05T17:00",
            "version": draft["version"],
            **kwargs,
        },
    )


def start(shop):
    draft = paste(shop, "1 kg eggless chocolate cake, 5 May 2030 at 5 pm")
    reviewed = save(shop, draft).raise_for_status().json()
    return decide(shop, reviewed).raise_for_status().json()


def simulate(monkeypatch, intent, lines, **fields):
    result = Conversation.model_validate(
        {
            "intent": intent,
            "lines": lines,
            "pickup": None,
            "time_quote": None,
            "notes": None,
            **fields,
        }
    )
    monkeypatch.setattr(orders, "interpret_turn", lambda *args: result)


def item(sku, quote, count=1, operation="set"):
    return {"sku": sku, "operation": operation, "quantity": count, "quote": quote}


def test_two_cake_sizes_are_kept_on_a_new_order(shop, monkeypatch):
    source = "1 kg cake and 1.5 kg cake on 5 May 2030 at 5 pm"
    simulate(
        monkeypatch, "order",
        [item("cake-1", "1 kg cake"), item("cake-15", "1.5 kg cake")],
        pickup="2030-05-05T17:00", time_quote="5 May 2030 at 5 pm",
    )
    draft = paste(shop, source)
    assert [line["sku"] for line in draft["items"]] == ["cake-1", "cake-15"]
    assert draft["total_paise"] == 200000
    assert shop.get("/api/bakery").json()["orders"] == []


@pytest.mark.parametrize(("phrase", "pickup", "quantity"), [
    ("ಎರಡು ಕಪ್‌ಕೇಕ್", "ನಾಳೆ ಸಂಜೆ ೫ ಗಂಟೆಗೆ", 2),
    ("௩ கப் கேக்", "நாளை மாலை ௫ மணிக்கு", 3),
    ("రెండు కప్ కేక్", "రేపు సాయంత్రం ౫ గంటలకు", 2),
    ("दोन कपकेक", "उद्या संध्याकाळी ५ वाजता", 2),
    ("৩ কাপকেক", "আগামীকাল বিকেল ৫ টায়", 3),
    ("٣ chocolate cupcakes", "tomorrow at ٥ pm", 3),
    ("two cupcakes", "naale sanje 5 gantege", 2),
])
def test_multilingual_order_keeps_original_evidence(shop, monkeypatch, phrase, pickup, quantity):
    from datetime import datetime

    from backend import finance
    from backend.pickup import IST

    monkeypatch.setattr(finance, "now", lambda: datetime(2030, 5, 1, 14, tzinfo=IST))
    simulate(monkeypatch, "order", [item("cupcake", phrase, quantity)])
    draft = paste(shop, f"{phrase}, {pickup}")
    assert draft["pickup"] == "2030-05-02T17:00"
    assert draft["evidence"]["item:cupcake"]["quote"] == phrase
    assert draft["evidence"]["pickup"]["quote"] == pickup
    assert draft["quantity"] == quantity and not draft["question"]
    assert shop.get("/api/bakery").json()["orders"] == []
    assert decide(shop, draft).raise_for_status().json()["quantity"] == quantity


def test_language_override_is_bound_to_import_and_survives_reload(shop, monkeypatch):
    simulate(monkeypatch, "order", [item("cupcake", "cupcakes", None)])
    request = {"source": "cupcakes", "customer": "Noor", "import_key": "sample", "language": "ta"}
    draft = shop.post("/api/messages", json=request).raise_for_status().json()
    assert "எண்ணிக்கை" in draft["reply_draft"]
    assert shop.get("/api/bakery").json()["drafts"][0]["reply_draft"] == draft["reply_draft"]
    assert shop.post("/api/messages", json={**request, "language": "kn"}).status_code == 409
    assert decide(shop, draft).status_code == 422


def test_mixed_language_changes_and_repeated_messages_require_approval(shop, monkeypatch):
    original = start(shop)
    simulate(monkeypatch, "change", [item("cupcake", "இரண்டு கப் கேக்", 2, "add")])
    revised = paste(shop, "இரண்டு கப் கேக் add please", original["thread_id"])
    assert revised["total_paise"] == 96000
    assert revised["notes"] == original["notes"] and revised["pickup"] == original["pickup"]
    assert shop.get("/api/bakery").json()["orders"] == [original]
    assert decide(shop, revised).raise_for_status().json()["revision"] == 2
    repeated = paste(shop, "இரண்டு கப் கேக் add please", original["thread_id"])
    assert repeated["duplicate"] and decide(shop, repeated).status_code == 422
    assert len(shop.get("/api/bakery").json()["orders"]) == 1


@pytest.mark.parametrize(("intent", "source"), [
    ("cancel", "ನನ್ನ ಆರ್ಡರ್ ರದ್ದು ಮಾಡಿ"),
    ("claim", "আমি ৫০০ টাকা অগ্রিম দিয়েছি"),
])
def test_multilingual_cancel_and_claim_are_review_only(shop, monkeypatch, intent, source):
    original = start(shop)
    simulate(monkeypatch, intent, [])
    proposal = paste(shop, source, original["thread_id"])
    assert proposal["source"] == source and proposal["intent"] == intent
    assert decide(shop, proposal).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == [original]


def test_native_digits_cannot_support_a_different_model_quantity(shop, monkeypatch):
    simulate(monkeypatch, "order", [item("cupcake", "৩ কাপকেক", 5)])
    proposal = paste(shop, "৩ কাপকেক আগামীকাল বিকেল ৫ টায়")
    assert proposal["question"] and decide(shop, proposal).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


def test_followup_replaces_one_unapproved_draft_and_requires_approval(shop, monkeypatch):
    original = paste(shop, "1 kg eggless chocolate cake, 5 May 2030 at 5 pm")
    original = save(shop, original).raise_for_status().json()
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg", 1)])
    corrected = paste(shop, "Make it 1.5 kg", original["thread_id"])
    assert corrected["intent"] == "order" and corrected["target_id"] is None
    assert corrected["total_paise"] == 120000 and corrected["pickup"] == original["pickup"]
    assert corrected["notes"] == original["notes"]
    assert corrected["evidence"]["prior_proposal"]["id"] == original["id"]
    assert shop.get("/api/bakery").json()["orders"] == []
    assert decide(shop, original).status_code == 409
    assert decide(shop, corrected).raise_for_status().json()["total_paise"] == 120000
    assert len(shop.get("/api/bakery").json()["orders"]) == 1


def test_followup_with_confirmed_order_and_pending_draft_requires_clarification(shop, monkeypatch):
    original = start(shop)
    pending = paste(shop, "Another cake for tomorrow", original["thread_id"])
    pending = save(shop, pending, separate_order=True, pickup="2030-05-06T17:00").raise_for_status().json()
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg")])
    correction = paste(shop, "Make it 1.5 kg", original["thread_id"])
    assert correction["question"] and correction["target_id"] is None
    assert decide(shop, correction).status_code == 422
    bakery = shop.get("/api/bakery").json()
    assert bakery["orders"] == [original]
    assert {draft["id"] for draft in bakery["drafts"]} == {pending["id"], correction["id"]}


def test_followup_during_approval_does_not_create_a_second_order(shop, monkeypatch):
    original = save(shop, paste(shop, "One cake")).raise_for_status().json()
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg")])
    interpret = orders.interpret_turn

    def approve_during_interpretation(*args):
        decide(shop, original).raise_for_status()
        return interpret(*args)

    monkeypatch.setattr(orders, "interpret_turn", approve_during_interpretation)
    correction = paste(shop, "Make it 1.5 kg", original["thread_id"])
    assert correction["question"] and decide(shop, correction).status_code == 422
    booked = shop.get("/api/bakery").json()["orders"]
    assert len(booked) == 1 and booked[0]["total_paise"] == 80000


def test_followup_with_two_unapproved_drafts_requires_clarification(shop, monkeypatch):
    first = paste(shop, "1 kg cake for the birthday")
    first = save(shop, first).raise_for_status().json()
    second = paste(shop, "Reserve a cake for another pickup", first["thread_id"])
    second = save(shop, second, pickup="2030-05-06T17:00").raise_for_status().json()
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg", 1)])
    correction = paste(shop, "Make it 1.5 kg", first["thread_id"])
    assert correction["question"] and decide(shop, correction).status_code == 422
    bakery = shop.get("/api/bakery").json()
    assert {draft["id"] for draft in bakery["drafts"]} == {first["id"], second["id"], correction["id"]}
    assert bakery["orders"] == []


@pytest.mark.parametrize("intent,source,lines", [
    ("change", "Do ya teen cupcakes add karo", [item("cupcake", "teen cupcakes", 3, "add")]),
    ("change", "Do Yatine Chocolate Cupcakes Chahi", [item("cupcake", "Do Yatine Chocolate Cupcakes", 2, "add")]),
    ("change", "Add 2-3 cupcakes", [item("cupcake", "3 cupcakes", 3, "add")]),
    ("change", "Add ٢ أو ٣ cupcakes", [item("cupcake", "٣ cupcakes", 3, "add")]),
    ("cancel", "Please don't cancel my order", []),
])
def test_ambiguous_count_and_negated_cancellation_remain_in_review(
    shop, monkeypatch, intent, source, lines
):
    original = start(shop)
    simulate(monkeypatch, intent, lines)
    draft = paste(shop, source, original["thread_id"])
    assert draft["question"]
    assert draft["intent"] != "cancel"
    assert decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == [original]


def test_change_preserves_customization_and_replays_receipt(shop, monkeypatch):
    original = start(shop)
    simulate(
        monkeypatch,
        "change",
        [item("cake-15", "1.5 kg"), item("cupcake", "6 chocolate cupcakes", 6, "add")],
    )
    changed = paste(
        shop, "Actually 1.5 kg aur 6 chocolate cupcakes bhi", original["thread_id"]
    )
    assert changed["target_id"] == original["id"]
    assert changed["total_paise"] == 168000
    assert changed["evidence"]["item:cake-15"]["quote"] == "1.5 kg"
    assert shop.get("/api/bakery").json()["orders"] == [original]
    simulate(monkeypatch, "change", [item("cupcake", "4 cupcakes", 4)])
    newer = paste(shop, "Haan 4 cupcakes theek hai, baaki same", original["thread_id"])
    assert decide(shop, changed).status_code == 409
    final = decide(shop, newer).raise_for_status().json()
    assert final["total_paise"] == 152000
    assert final["revision"] == 2
    assert final["pickup"] == original["pickup"]
    assert final["notes"] == original["notes"]
    assert decide(shop, newer).json() == final
    assert shop.get("/api/bakery").json()["orders"] == [final]


def test_followup_preserves_pending_time_and_inscription(shop, monkeypatch):
    order = start(shop)
    simulate(monkeypatch, "change", [item("cupcake", "6 cupcakes", 6)],
             pickup="2030-05-06T18:00", time_quote="6 May 2030 at 6 pm", notes="Happy day")
    prior = paste(shop, "6 cupcakes, 6 May 2030 at 6 pm, write Happy day", order["thread_id"])
    assert decide(shop, prior).status_code == 409
    simulate(monkeypatch, "change", [item("cupcake", "3 cupcakes", 3)])
    revised = paste(shop, "3 cupcakes, rest same", order["thread_id"])
    assert revised["pickup"] == "2030-05-06T18:00"
    assert revised["notes"] == "Happy day"
    assert revised["evidence"]["notes"]["message_id"] == prior["id"]
    assert decide(shop, revised).raise_for_status().json()["notes"] == "Happy day"


def test_duplicate_and_distinct_second_order(shop):
    draft = paste(shop, "A cake", key="first")
    assert paste(shop, "A cake", key="first") == draft
    assert (
        shop.post(
            "/api/messages",
            json={"customer": "Ananya", "source": "Changed", "import_key": "first"},
        ).status_code
        == 409
    )
    assert len(shop.get("/api/inbox").json()[0]["messages"]) == 1
    first = decide(shop, save(shop, draft).json()).json()
    duplicate = paste(shop, "A cake", draft["thread_id"])
    assert duplicate["duplicate"]
    assert decide(shop, duplicate).status_code == 422
    assert save(shop, duplicate).status_code == 409
    approved = save(shop, duplicate, separate_order=True).raise_for_status().json()
    second = decide(shop, approved).raise_for_status().json()
    assert first["id"] != second["id"]
    assert len(shop.get("/api/bakery").json()["orders"]) == 2


def test_ambiguity_and_same_names(shop, monkeypatch):
    first = start(shop)
    second = start(shop)
    assert first["thread_id"] != second["thread_id"]
    pending = paste(shop, "A second cake", first["thread_id"])
    assert save(shop, pending, target_id=second["id"]).status_code == 404
    decide(shop, save(shop, pending, separate_order=True).json()).raise_for_status()
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg")])
    draft = paste(shop, "Make it 1.5 kg", first["thread_id"])
    assert draft["target_id"] is None
    assert "Which order" in draft["question"]
    assert decide(shop, draft).status_code == 422
    assert len(shop.get("/api/bakery").json()["orders"]) == 3


@pytest.mark.parametrize("intent", ["claim", "cancel", "enquiry", "unclear"])
def test_non_order_is_not_approved(shop, monkeypatch, intent):
    simulate(monkeypatch, intent, [])
    draft = paste(shop, "Could you confirm?", key="check")
    assert draft["question"]
    assert decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


@pytest.mark.parametrize(
    "line",
    [
        item("cupcake", "9 cupcakes", 9),
        item("cake-1", "4 cupcakes", 4),
        item("cupcake", "4 cupcakes", 9),
        item("invented", "4 cupcakes", 4),
    ],
)
def test_unsupported_evidence(shop, monkeypatch, line):
    simulate(monkeypatch, "order", [line])
    draft = paste(shop, "I want 4 cupcakes")
    assert draft["question"]
    assert decide(shop, draft).status_code == 422


@pytest.mark.parametrize(("source", "sku", "quantity"), [
    ("Cupcakes tomorrow at 5 pm", "cupcake", 5),
    ("Cupcakes for ₹80 tomorrow at 5 pm", "cupcake", 80),
    ("Two cupcakes and 3 brownies tomorrow at 5 pm", "cupcake", 3),
    ("1 kg cake and 1.5 kg cake tomorrow at 5 pm", "cake-1", 1),
    ("2 cakes of 1 kg tomorrow at 5 pm", "cake-1", 1),
])
def test_unrelated_numbers_cannot_supply_quantity(shop, monkeypatch, source, sku, quantity):
    simulate(monkeypatch, "order", [item(sku, source, quantity)])
    draft = paste(shop, source)
    assert draft["question"] and decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


def test_manual_multi_item_edit_and_partial_removal(shop, monkeypatch):
    draft = paste(shop, "Cake and brownies")
    reviewed = save(
        shop,
        draft,
        items=[{"sku": "cake-1", "quantity": 1}, {"sku": "brownie", "quantity": 3}],
    ).json()
    order = decide(shop, reviewed).json()
    assert order["total_paise"] == 104000
    simulate(monkeypatch, "change", [item("brownie", "brownies", None, "remove")])
    removal = paste(shop, "Remove brownies only", order["thread_id"])
    assert removal["total_paise"] == 80000
    assert decide(shop, removal).json()["revision"] == 2
    simulate(monkeypatch, "change", [item("cake-1", "1 kg cake", None, "remove")])
    last = paste(shop, "Remove the 1 kg cake", order["thread_id"])
    assert decide(shop, last).status_code == 422
    assert shop.get("/api/bakery").json()["orders"][0]["total_paise"] == 80000


@pytest.mark.parametrize(
    "pickup", ["2030-06-05T17:00", "2030-05-05T05:00", "2030-05-06T17:00"]
)
def test_incorrect_time_or_date_cannot_be_approved(shop, monkeypatch, pickup):
    simulate(
        monkeypatch,
        "order",
        [item("cupcake", "4 cupcakes", 4)],
        pickup=pickup,
        time_quote="5 May 2030 at 5 pm",
    )
    draft = paste(shop, "4 cupcakes for 5 May 2030 at 5 pm")
    assert draft["question"]
    assert decide(shop, draft).status_code == 422


def test_stale_revision_preserves_order(shop, monkeypatch):
    first = start(shop)
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg")])
    change = paste(shop, "Make it 1.5 kg", first["thread_id"])
    assert decide(shop, change).raise_for_status().json()["revision"] == 2
    assert decide(shop, change).json()["revision"] == 2
    assert shop.get("/api/bakery").json()["orders"][0]["notes"] == first["notes"]
