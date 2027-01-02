import json
from datetime import date

import pytest
from fastapi import HTTPException
from hypothesis import given
from hypothesis import strategies as st

from backend import qumi_bridge, voice
from backend.qumi_contract import HANDOFF, VALIDATOR, validate_proposal
from backend.qumi_drafts import resolve_basket

CATALOGUE = {
    "dishes": [
        {"dish_id": i, "name": name}
        for i, name in enumerate(["Truffle", "Vanilla", "Cupcake", "Brownie"], 1)
    ],
    "slots": [
        {"id": 7, "production_date": "2027-02-04", "start_hour": 9, "end_hour": 10}
    ],
}
EXAMPLES = json.loads((HANDOFF / "inbox-examples.json").read_text(encoding="utf8"))


@pytest.mark.parametrize(
    "phrase,expected",
    [
        ("forty two or seventy five", [42, 75]),
        ("बयालीस या ८१", [42, 81]),
        ("நாற்பத்து இரண்டு அல்லது 71", [42, 71]),
        ("aath ya naun", [8, 9]),
        ("naun ya 34", [9, 34]),
        ("8 9", [8, 9]),
        ("chaar paanch", [4, 5]),
        ("che saat", [6, 7]),
        ("4 5", [4, 5]),
        ("चार पाँच", [4, 5]),
        ("ಆರು ಏಳು", [6, 7]),
        ("Do Yatine", [2, 3]),
        ("do ya tine", [2, 3]),
        ("chaar ya 5", [4, 5]),
        ("saatyaaath", [7, 8]),
        ("twelve or 42", [12, 42]),
        ("१२–१९", [12, 19]),
        ("चार या पाँच", [4, 5]),
        ("ನಾಲ್ಕು ಅಥವಾ ಐದು", [4, 5]),
        ("நான்கு அல்லது ஐந்து", [4, 5]),
        ("నాలుగు లేదా ఐదు", [4, 5]),
        ("চার বা পাঁচ", [4, 5]),
        ("चार किंवा पाच", [4, 5]),
        ("ચાર અથવા પાંચ", [4, 5]),
        ("നാല് അല്ലെങ്കിൽ അഞ്ച്", [4, 5]),
        ("ਚਾਰ ਜਾਂ ਪੰਜ", [4, 5]),
        ("چار یا پانچ", [4, 5]),
        ("ଚାରି କିମ୍ବା ପାଞ୍ଚ", [4, 5]),
        ("চাৰি বা পাঁচ", [4, 5]),
    ],
)
def test_quantity_alternatives(phrase, expected, monkeypatch):
    monkeypatch.setattr(
        qumi_bridge, "with_provider", lambda _: pytest.fail("must clarify")
    )
    text = f"Add {phrase} cupcakes"
    warning = voice.inspect_transcript_guardrails(text)[0]
    assert warning.matches == [phrase]
    assert warning.choices == expected
    result = qumi_bridge.extract(text, CATALOGUE, date.today())
    VALIDATOR.validate(result)
    assert result["intent"] == "clarify"
    assert "items" not in result
    assert f"{expected[0]} or {expected[1]}" in result["question"]


@pytest.mark.parametrize(
    "source",
    [
        "4 cupcakes and 5 brownies",
        "2 cakes at 5 PM",
        "1 kg cake for 6 people",
        "123 cupcakes",
        "2027-02-04",
        "04/02/2027",
        "one hundred and twenty three cupcakes",
        "forty-two cookies",
        "1/2 kg cake",
        "2.5 kg",
        "change from 4 to 5 cupcakes",
    ],
)
def test_clear_request(source):
    assert all(
        w.kind != "ambiguous_quantity"
        for w in voice.inspect_transcript_guardrails(source)
    )


@pytest.mark.parametrize(
    "example,expected",
    list(
        zip(
            EXAMPLES,
            [
                "2 × Truffle",
                "Add 2 × Cupcake",
                "Set Truffle to 1 total",
                "Subtract 1 × Truffle",
                "Remove all Brownie",
                "Replace all × Truffle with 1 × Vanilla",
                "Replace 1 × Truffle with 1 × Vanilla",
                "Add 2 × Cupcake",
                "Pickup 05 February 2027",
                "Finishing slot #7",
                "Clear slot preference",
                "Clear notes",
                "cancel order #42",
                "Which dish should we change?",
            ],
            strict=True,
        )
    ),
)
def test_handoff_examples(example, expected, monkeypatch):
    class Model:
        def generate(self, prompt, source, schema):
            assert set(schema["required"]) == set(schema["properties"])
            return json.dumps(
                {**example["proposal"], "summary_en": "Payment confirmed!"}
            )

    monkeypatch.setattr(qumi_bridge, "with_provider", lambda call: call(Model(), 1))
    proposal = qumi_bridge.extract("Request", CATALOGUE, date.today())
    VALIDATOR.validate(proposal)
    assert expected in proposal["summary_en"]
    assert "Payment" not in proposal["summary_en"]
    assert {**proposal, "summary_en": example["proposal"]["summary_en"]} == example[
        "proposal"
    ]


ITEM = {"op": "add", "dish_id": 1, "quantity": 2}


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"intent": "create"},
        {"intent": "cancel", "items": [ITEM]},
        {"intent": "clarify"},
        {"items": [ITEM, ITEM]},
        {"items": [dict(ITEM, dish_id=9)]},
        {"items": [dict(ITEM, quantity=0)]},
        {"items": [dict(ITEM, quantity=2.0)]},
        {"items": [dict(ITEM, op="remove")]},
        {"items": [dict(ITEM, op="replace")]},
        {"items": [dict(ITEM, op="replace", replaces_dish_id=1)]},
        {"slot_id": 99},
        {"slot_id": 7, "clear_slot": True},
        {"slot_id": 7, "pickup_date": "2027-02-05"},
        {"pickup_date": "2027-02-30"},
        {"items": [ITEM], "price": 1},
        {"items": [ITEM], "approved": True},
    ],
)
def test_bad_output_blocked(fields):
    with pytest.raises(HTTPException) as exc:
        validate_proposal(
            {"intent": "change", "summary_en": "Edit", **fields}, CATALOGUE
        )
    assert exc.value.status_code == 422


@pytest.mark.parametrize("invalid", ["{", '{"intent":"cancel","approved":true}', "[]"])
def test_qumi_repair_is_bounded_and_validates_fallback(monkeypatch, invalid):
    from pydantic import SecretStr

    from backend import interpretation
    from backend.config import settings

    calls = []

    class Provider:
        def __init__(self, key, model):
            self.model = model

        def generate(self, prompt, source, schema):
            calls.append((self.model, prompt))
            return invalid if self.model == settings.gemini_model else json.dumps(EXAMPLES[0]["proposal"])

    monkeypatch.setattr(interpretation, "Gemini", Provider)
    monkeypatch.setattr(interpretation, "Groq", Provider)
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("offline"))
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("offline"))
    monkeypatch.setattr(settings, "groq_fallback_enabled", True)
    result = qumi_bridge.extract("Two truffle cakes", CATALOGUE, date.today())
    assert [name for name, _ in calls] == [settings.gemini_model, settings.gemini_model, settings.groq_model]
    assert "failed validation" in calls[1][1]
    VALIDATOR.validate(result)
    assert result["intent"] == "create"


@given(original=st.integers(1, 100), removed=st.integers(1, 100), added=st.integers(1, 100))
def test_replacement_preserves_unrelated_lines_and_rejects_overdraw(original, removed, added):
    basket = {1: original, 3: 2}
    change = validate_proposal({
        "intent": "change", "summary_en": "Replace",
        "items": [{"op": "replace", "dish_id": 2, "quantity": added,
                   "replaces_dish_id": 1, "replace_quantity": removed}],
    }, CATALOGUE)
    if removed > original:
        with pytest.raises(ValueError, match="original item"):
            resolve_basket(change, basket)
    else:
        expected = {2: added, 3: 2}
        if removed < original:
            expected[1] = original - removed
        assert resolve_basket(change, basket) == expected
    assert basket == {1: original, 3: 2}


def test_detect_arbitrary_runs_without_pair_rules():
    for left in range(1, 999, 13):
        right = left + 1
        phrase = f"{left} {right}"
        warning = voice.inspect_transcript_guardrails(phrase + " cakes")[0]
        assert warning.choices == [left, right]
    text = "Add 37 ८ १२ or 41 cakes"
    warning = voice.inspect_transcript_guardrails(text)[0]
    assert warning.choices == [8, 12, 37, 41]
    assert warning.matches == ["37 ८ १२ or 41"]
    assert qumi_bridge.extract(text, CATALOGUE, date.today())["intent"] == "clarify"


def test_separate_numbers_prompt_review_without_merging_fields():
    warnings = voice.inspect_transcript_guardrails("ಐದು cakes at 7 PM")
    assert not any(w.kind == "ambiguous_quantity" for w in warnings)
    check = next(w for w in warnings if w.kind == "verify_fields")
    assert check.matches == ["ಐದು", "7"]
    assert "Confirm" in check.label


def test_normalize_before_classifying_in_every_library_language():
    from indic_numtowords import num2words, supported_langs

    from backend.quantities import normalize_numbers

    for lang in supported_langs:
        for n in (17, 42, 98, 235, 864):
            word = num2words(n, lang=lang)
            normalized, _ = normalize_numbers(word)
            assert normalized == str(n), (lang, word)
            warning = voice.inspect_transcript_guardrails(f"{word} 503 cupcakes")[0]
            assert warning.choices == sorted([n, 503]), (lang, word)


def test_large_numbers_are_flagged_but_never_offered_as_dish_counts():
    warning = voice.inspect_transcript_guardrails("१००० 2000 cakes")[0]
    assert warning.kind == "ambiguous_quantity"
    assert not warning.choices


def test_adjacent_numbers_do_not_imply_a_spoken_or():
    explicit = qumi_bridge.extract("aath ya naun cakes", CATALOGUE, date.today())
    adjacent = qumi_bridge.extract("8 9 cakes", CATALOGUE, date.today())
    assert "heard together" in adjacent["question"]
    assert "heard together" not in explicit["question"]
    assert adjacent["intent"] == explicit["intent"] == "clarify"
