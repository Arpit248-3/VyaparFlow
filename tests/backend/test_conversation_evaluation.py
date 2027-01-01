"""Held-out conversation cases. Explicit opt-in only, with synthetic customer text."""

import os
from time import monotonic, sleep

import pytest

from backend import interpretation
from backend.conversations import Conversation, interpret_turn
from backend.orders import CATALOGUE
from tests.backend.reliability import MeasuredProvider, record_evaluation

CONTEXT = [{
    "items": [{"sku": "cake-1", "quantity": 1, "product": "Eggless chocolate cake · 1 kg"}],
    "pickup": "2030-09-15T16:00", "notes": "Happy birthday Noor",
}]

# Fixed before execution. Expected changes contain only the affected lines.
CASES = [
    ("en-multi", "Please pack 2 chocolate cupcakes and 5 classic brownies for 23 May 2030 at 2 pm.",
     False, "order", {"cupcake": 2, "brownie": 5}, "2030-05-23T14:00"),
    ("hi-order", "12 अगस्त 2030 को शाम 6 बजे पिकअप के लिए 3 चॉकलेट कपकेक चाहिए।",
     False, "order", {"cupcake": 3}, "2030-08-12T18:00"),
    ("hinglish", "7 September 2030 ko 11 am pickup, 4 classic brownies chahiye.",
     False, "order", {"brownie": 4}, "2030-09-07T11:00"),
    ("change-size", "Make the cake 1.5 kg instead. Keep the rest as agreed.",
     True, "change", {"cake-15": 1}, None),
    ("change-add", "Usi cake ke saath 3 chocolate cupcakes bhi add kar do.",
     True, "change", {"cupcake": 3}, None),
    ("missing-time", "I need 2 classic brownies for pickup on 20 May 2030.",
     False, "order", {"brownie": 2}, None),
    ("missing-count", "I want chocolate cupcakes for pickup on 19 May 2030 at 10 am.",
     False, "order", {"cupcake": None}, "2030-05-19T10:00"),
    ("question", "Can I get a price for a classic brownie?",
     False, "enquiry", {}, None),
    ("cancel", "Please cancel my existing cake order.",
     True, "cancel", {}, None),
    ("claim", "Maine 500 advance bhej diya hai.",
     True, "claim", {}, None),
]


@pytest.mark.parametrize("label,source,has_order,intent,lines,pickup", CASES, ids=[c[0] for c in CASES])
def test_conversation_evaluation(
    label, source, has_order, intent, lines, pickup, monkeypatch, record_property
):
    if os.getenv("VYAPARFLOW_CONVERSATION_TEST") != "1":
        pytest.skip("Conversation evaluation requires explicit opt-in")
    calls = []
    for name in ("Gemini", "Groq"):
        provider = getattr(interpretation, name)
        monkeypatch.setattr(
            interpretation, name,
            lambda *args, provider=provider: MeasuredProvider(provider(*args), Conversation, calls),
        )
    sleep(2)
    started = monotonic()
    result = interpret_turn(source, {sku: name for sku, name, _ in CATALOGUE},
                            CONTEXT if has_order else [], [])
    ms = round((monotonic() - started) * 1000)
    actual = {line.sku: line.quantity for line in result.lines} if result else None
    correct_fields = (
        actual == lines and result.pickup == pickup
        and all(line.quote in source for line in result.lines)
        and (not pickup or bool(result.time_quote and result.time_quote in source))
        and (label != "change-add" or result.lines[0].operation == "add")
    )
    record_evaluation(
        record_property, group="conversation", label=label, calls=calls, ms=ms,
        intent=bool(result and result.intent == intent),
        fields=correct_fields if intent in ("order", "change") else None,
        clarification=correct_fields if label.startswith("missing-") else None,
        blocked=None, unsafe_write=None,
    )
    if result is None:
        pytest.fail(f"{label}: no validated result in {ms} ms", pytrace=False)
    print(label, ms, result.intent, actual, result.pickup)
    assert result.intent == intent
    assert actual == lines
    assert result.pickup == pickup
    assert all(line.quote in source for line in result.lines)
    if pickup:
        assert result.time_quote and result.time_quote in source
    if label == "change-add":
        assert result.lines[0].operation == "add"
