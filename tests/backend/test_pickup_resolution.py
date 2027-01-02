from datetime import UTC, datetime, timedelta

import pytest

from backend import finance, orders
from backend.config import settings
from backend.pickup import IST, resolve_pickup
from tests.backend.test_conversations import decide, item, paste, save, simulate, start
from tests.backend.test_inventory import isolated_shop

# 1 May 2030, 14:00 in India. The same UTC date and DST assumptions are not required.
REFERENCE = datetime(2030, 5, 1, 8, 30, tzinfo=UTC)


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        yield client


@pytest.mark.parametrize(("source", "expected", "quote"), [
    ("Didi, aaj evening 5 baje ke liye 1 kg cake chahiye.", "2030-05-01T17:00", "aaj evening 5 baje"),
    ("Pickup tomorrow at 5 pm.", "2030-05-02T17:00", "tomorrow at 5 pm."),
    ("Tomorrow evening at 5 please", "2030-05-02T17:00", "Tomorrow evening at 5"),
    ("Pickup day after tomorrow at 17:40.", "2030-05-03T17:40", "day after tomorrow at 17:40"),
    ("Kal morning 10 baje pickup", "2030-05-02T10:00", "Kal morning 10 baje"),
    ("Parso shaam 6:30 baje", "2030-05-03T18:30", "Parso shaam 6:30 baje"),
    ("Friday at noon", "2030-05-03T12:00", "Friday at noon"),
    ("Next Monday at 5 pm", "2030-05-06T17:00", "Next Monday at 5 pm"),
    ("നാളെ വൈകിട്ട് 5", "2030-05-02T17:00", "നാളെ വൈകിട്ട് 5"),
    ("કાલે સાંજે ૫", "2030-05-02T17:00", "કાલે સાંજે ૫"),
    ("ਭਲਕੇ ਸ਼ਾਮ ੫", "2030-05-02T17:00", "ਭਲਕੇ ਸ਼ਾਮ ੫"),
    ("آنے والے کل شام ۵", "2030-05-02T17:00", "آنے والے کل شام ۵"),
    ("ଆସନ୍ତାକାଲି ସନ୍ଧ୍ୟା ୫", "2030-05-02T17:00", "ଆସନ୍ତାକାଲି ସନ୍ଧ୍ୟା ୫"),
    ("কাইলৈ সন্ধিয়া ৫", "2030-05-02T17:00", "কাইলৈ সন্ধিয়া ৫"),
    ("naale vaikittu 5", "2030-05-02T17:00", "naale vaikittu 5"),
    ("kaale saanje 5", "2030-05-02T17:00", "kaale saanje 5"),
    ("Pick up on 2030-05-05 at 19:15", "2030-05-05T19:15", "2030-05-05 at 19:15"),
    ("१९ जुलाई २०३० को शाम ५ बजे", "2030-07-19T17:00", "१९ जुलाई २०३० को शाम ५ बजे"),
    ("२१ जुलाई २०३० को शाम ६ बजे चॉकलेट केक चाहिए", "2030-07-21T18:00", "२१ जुलाई २०३० को शाम ६ बजे"),
    ("कल शाम ६ बजे चॉकलेट केक चाहिए", "2030-05-02T18:00", "कल शाम ६ बजे"),
    ("ನಾಳೆ ಬೆಳಿಗ್ಗೆ ೧೦ ಗಂಟೆಗೆ", "2030-05-02T10:00", "ನಾಳೆ ಬೆಳಿಗ್ಗೆ ೧೦ ಗಂಟೆಗೆ"),
    ("நாளை மாலை ௫ மணிக்கு", "2030-05-02T17:00", "நாளை மாலை ௫ மணிக்கு"),
    ("రేపు ఉదయం ౧౦ గంటలకు", "2030-05-02T10:00", "రేపు ఉదయం ౧౦ గంటలకు"),
    ("Tomorrow at 12 am", "2030-05-02T00:00", "Tomorrow at 12 am"),
])
def test_supported_source_phrases(source, expected, quote):
    result = resolve_pickup(source, REFERENCE)
    assert (result.status, result.value, result.quote) == ("resolved", expected, quote)


@pytest.mark.parametrize(("source", "status"), [
    ("Kal shaam pickup", "missing"),
    ("Kal evening 2 brownies", "ambiguous"),
    ("Tomorrow morning two cakes", "ambiguous"),
    ("நாளை மாலை ௨ பிரவுனிகள் வேண்டும்", "ambiguous"),
    ("Today at 5", "ambiguous"),
    ("Kal 5 baje", "ambiguous"),
    ("Today or tomorrow at 5 pm", "ambiguous"),
    ("Pickup tomorrow at either 5 pm or 6 pm", "ambiguous"),
    ("Pick up 31 February 2030 at 5 pm", "invalid"),
    ("Tomorrow at 25:00", "invalid"),
    ("Tomorrow at 7:62 pm", "invalid"),
    ("Today at 10 am", "past"),
    ("Tomorrow, Friday at 5 pm", "ambiguous"),
    ("Wednesday at 5 pm", "ambiguous"),
    ("Tomorrow morning 5 pm", "ambiguous"),
    ("Today at 14:00", "past"),
    ("Tomorrow, but not at 5 pm", "ambiguous"),
])
def test_unsafe_phrases_need_owner_input(source, status):
    result = resolve_pickup(source, REFERENCE)
    assert (result.status, result.value) == (status, None)


def test_business_date_changes_at_indian_midnight():
    ref = datetime(2030, 5, 1, 19, tzinfo=UTC)
    assert resolve_pickup("Aaj evening 5 baje", ref).value == "2030-05-02T17:00"


def test_approval_revalidates_the_configured_preparation_notice(shop, monkeypatch):
    monkeypatch.setattr(settings, "minimum_pickup_notice_minutes", 30)
    assert resolve_pickup("Today at 2:15 pm", REFERENCE, 30).status == "too_soon"
    assert resolve_pickup("Today at 2:30 pm", REFERENCE, 30).value == "2030-05-01T14:30"
    proposal = paste(shop, "One 1 kg cake, please")
    soon = (datetime.now(IST) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M")
    edited = save(shop, proposal, pickup=soon).raise_for_status().json()
    response = decide(shop, edited)
    assert response.status_code == 422 and "preparation notice" in response.json()["detail"]
    assert shop.get("/api/bakery").json()["orders"] == []


def test_order_resolves_relative_pickup_without_a_provider_date(shop, monkeypatch):
    monkeypatch.setattr(finance, "now", lambda: REFERENCE)
    simulate(monkeypatch, "order", [item("cake-1", "1 kg eggless chocolate cake", 1)], notes="Happy Birthday Aarav")
    draft = paste(shop, "Didi, aaj evening 5 baje ke liye 1 kg eggless chocolate cake chahiye. Happy Birthday Aarav likhna.")
    assert (draft["pickup"], draft["total_paise"], draft["question"]) == ("2030-05-01T17:00", 80000, None)
    assert draft["evidence"]["pickup"]["quote"] == "aaj evening 5 baje"
    assert shop.get("/api/bakery").json()["orders"] == []
    order = decide(shop, draft).raise_for_status().json()
    assert (order["pickup"], order["notes"]) == ("2030-05-01T17:00", "Happy Birthday Aarav")


def test_unresolved_pickup_change_cannot_reuse_confirmed_time(shop, monkeypatch):
    monkeypatch.setattr(finance, "now", lambda: REFERENCE)
    original = start(shop)
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg", 1)])
    change = paste(shop, "Make it 1.5 kg, and move the pickup to kal 5 baje.", original["thread_id"])
    assert change["question"] and change["pickup"] is None
    assert decide(shop, change).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == [original]


def test_conversation_interpreter_uses_the_business_reference_clock(monkeypatch):
    from backend import conversations

    def provider_call(_provider, prompt, source, schema_type, _attempts):
        assert "2030-05-01T14:00+05:30 in Asia/Kolkata" in prompt
        assert source == "Kal morning 10 baje"
        return schema_type(intent="order", lines=[], pickup=None, time_quote=None, notes=None)

    monkeypatch.setattr(conversations, "generate", provider_call)
    monkeypatch.setattr(conversations, "with_provider", lambda callback: callback(None, 1))
    result = orders.interpret_turn("Kal morning 10 baje", {}, [], [], REFERENCE)
    assert result.intent == "order"


def test_date_without_clock_never_inherits_model_midnight(monkeypatch):
    from backend import conversations

    def provider_call(_provider, prompt, source, schema_type, _attempts):
        return schema_type(intent="order", lines=[], pickup="2030-05-10T00:00",
                           time_quote="10 May 2030", notes=None)

    monkeypatch.setattr(conversations, "generate", provider_call)
    monkeypatch.setattr(conversations, "with_provider", lambda callback: callback(None, 1))
    result = orders.interpret_turn("Pickup on 10 May 2030", {}, [], [], REFERENCE)
    assert result.pickup is None and result.time_quote is None


PHASE1_IST_CLOCK = datetime(2027, 1, 1, 16, 15, tzinfo=IST)


@pytest.mark.parametrize(("source", "expected_value", "expected_ist"), [
    ("aaj evening 5 baje", "2027-01-01T17:00", "2027-01-01T17:00:00+05:30"),
    ("kal subah 10 baje", "2027-01-02T10:00", "2027-01-02T10:00:00+05:30"),
    ("parso shaam 6:30 baje", "2027-01-03T18:30", "2027-01-03T18:30:00+05:30"),
    ("aaj raat 8 baje", "2027-01-01T20:00", "2027-01-01T20:00:00+05:30"),
])
def test_phase1_ist_relative_datetime_resolution(source, expected_value, expected_ist):
    result = resolve_pickup(source, PHASE1_IST_CLOCK)
    assert result.status == "resolved"
    assert result.value == expected_value
    assert result.iso_ist == expected_ist
    assert result.clarification_required is False


@pytest.mark.parametrize(("source", "expected_status"), [
    ("kal evening", "missing"),
    ("aaj subah 10 baje", "past"),
])
def test_phase1_ist_ambiguous_or_past_requires_clarification(shop, monkeypatch, source, expected_status):
    monkeypatch.setattr(finance, "now", lambda: PHASE1_IST_CLOCK.astimezone(UTC))
    resolved = resolve_pickup(source, PHASE1_IST_CLOCK)
    assert resolved.status == expected_status
    assert resolved.value is None
    assert resolved.clarification_required is True

    simulate(monkeypatch, "order", [item("cupcake", "2 cupcakes", 2)])
    draft = paste(shop, f"2 cupcakes for {source}")
    assert draft["pickup"] is None
    assert draft["question"]
    assert draft["clarification_required"] is True
    assert draft["clarification_code"] == "CLARIFICATION_REQUIRED"
    assert decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


@pytest.mark.parametrize("phrase", [
    "do ya teen",
    "2-3 cupcakes",
    "ek ya do",
    "Do Yatine Chocolate Cupcakes Chahi",
])
def test_phase1_ambiguous_quantities_trigger_clarification(shop, monkeypatch, phrase):
    monkeypatch.setattr(finance, "now", lambda: PHASE1_IST_CLOCK.astimezone(UTC))
    simulate(monkeypatch, "order", [item("cupcake", phrase, 2)])
    draft = paste(shop, f"{phrase} kal subah 10 baje")
    assert draft["clarification_required"] is True
    assert draft["clarification_code"] == "CLARIFICATION_REQUIRED"
    assert draft["question"]
    assert decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


def test_single_message_extract_honors_business_clock(shop, monkeypatch):
    from backend import interpretation

    monkeypatch.setattr(finance, "now", lambda: PHASE1_IST_CLOCK.astimezone(UTC))
    monkeypatch.setattr(
        interpretation,
        "with_provider",
        lambda call: call(
            type(
                "_FakeProvider",
                (),
                {
                    "generate": staticmethod(
                        lambda *_args: '{"sku":"brownie","quantity":2,"pickup":null,"notes":"","intent":"order"}'
                    )
                },
            )(),
            1,
        ),
    )
    res = shop.post(
        "/api/messages",
        json={"customer": "Rohan", "source": "aaj evening 5 baje 2 brownies"},
    )
    assert res.status_code == 201
    assert res.json()["pickup"] == "2027-01-01T17:00"
