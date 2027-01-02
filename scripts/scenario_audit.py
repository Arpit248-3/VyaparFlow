"""Generate fictional requests and check deterministic rules, without network calls."""
import argparse
import json
import random
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from fastapi import HTTPException

from backend.conversations import (
    has_payment_claim_signal,
    is_confirmation_enquiry,
    mentioned_order_number,
)
from backend.pickup import IST, resolve_pickup
from backend.quantities import AMBIGUOUS_COUNT
from backend.qumi_contract import validate_proposal
from backend.qumi_drafts import request_digest, resolve_basket

# Language cues are native or Romanized. Operation templates are deliberately mixed with English.
CUES = {
    "en": ("Please", "Hi"), "hi": ("कृपया", "कृपया बताएं"), "hi-Latn": ("Didi", "Kripya"),
    "kn": ("ದಯವಿಟ್ಟು", "Dayavittu"), "ta": ("தயவுசெய்து", "Thayavu seithu"),
    "te": ("దయచేసి", "Dayachesi"), "ml": ("ദയവായി", "Dayavaayi"),
    "mr": ("कृपया", "Krupaya"), "bn": ("অনুগ্রহ করে", "Onugroho kore"),
    "gu": ("કૃપા કરીને", "Krupa karine"), "pa": ("ਕਿਰਪਾ ਕਰਕੇ", "Kirpa karke"),
    "ur": ("براہ کرم", "Barah karam"), "or": ("ଦୟାକରି", "Dayakari"),
    "as": ("অনুগ্ৰহ কৰি", "Onugroho kori"),
}
CATALOGUE = {"dishes": [{"dish_id": i, "name": name} for i, name in enumerate(
    ("Chocolate truffle cake", "Vanilla cake", "Chocolate cupcake", "Classic brownie"), 1
)], "slots": []}
REFERENCE = datetime(2030, 1, 1, 10, tzinfo=IST)
OPERATIONS = (
    "create", "add", "set", "subtract", "remove", "replace", "cancel", "enquiry",
    "claim", "question", "invalid_reference", "ambiguous_quantity", "ambiguous_time",
    "conflict", "duplicate", "pickup_change", "inscription",
)


def generate(seed, count):
    rng = random.Random(seed)
    for index in range(count):
        lang = list(CUES)[index % len(CUES)]
        op = OPERATIONS[(index // len(CUES)) % len(OPERATIONS)]
        cue = CUES[lang][rng.randrange(2)]
        day = REFERENCE.date() + timedelta(days=1 + rng.randrange(365))
        hour = rng.randrange(13, 21)
        minute = rng.choice((0, 15, 30, 45))
        pickup = f"{day}T{hour:02}:{minute:02}"
        when = f"{day} at {hour % 12}:{minute:02} pm"
        quantity = rng.randint(1, 4)
        dish = rng.choice((3, 4))
        name = CATALOGUE["dishes"][dish - 1]["name"]
        order = rng.randint(100, 9999)
        ref = f"order #{order}"
        extra = rng.choice(("thank you", "for collection", "please confirm", "for pickup"))
        if op == "question":
            extra = f"for {quantity} guests on {day}"
        line = {"dish_id": dish, "quantity": quantity, "op": "set"}
        proposal = {"intent": "change", "summary_en": "Review request", "order_id": order}
        original = {1: 4, dish: 5}
        expected = {**original}
        expected_pickup = None
        if op in ("create", "duplicate"):
            phrase = f"{quantity} × {name} for {when}"
            proposal = {"intent": "create", "summary_en": "New request", "items": [line], "pickup_date": str(day)}
            original = {}
            expected = {dish: quantity}
            expected_pickup = pickup
        elif op in ("add", "set", "subtract", "remove"):
            phrase = f"{op} {quantity} × {name} on {ref}"
            line["op"] = op
            if op == "remove":
                phrase = f"remove all {name} from {ref}"
                line.pop("quantity")
                del expected[dish]
            else:
                expected[dish] = {"add": 5 + quantity, "set": quantity, "subtract": 5 - quantity}[op]
            proposal["items"] = [line]
        elif op == "replace":
            phrase = f"replace {quantity} chocolate truffle cakes with one vanilla cake on {ref}"
            proposal["items"] = [{"op": "replace", "dish_id": 2, "quantity": 1,
                                  "replaces_dish_id": 1, "replace_quantity": quantity}]
            expected[2] = 1
            if quantity == 4:
                del expected[1]
            else:
                expected[1] -= quantity
        elif op == "pickup_change":
            phrase = f"move {ref} to {when}"
            proposal["pickup_date"] = str(day)
            expected_pickup = pickup
        elif op == "inscription":
            note = rng.choice(("Happy birthday", "Best wishes", "Congratulations"))
            phrase = f"write {note} on {ref}"
            proposal["notes"] = note
        elif op == "cancel":
            phrase = f"cancel {ref} in full"
            proposal["intent"] = "cancel"
        elif op == "invalid_reference":
            phrase = f"add {quantity} unknown items to {ref}"
            proposal["items"] = [dict(line, dish_id=999999)]
        else:
            proposal = None
            phrase = {
                "enquiry": f"is {ref} confirmed? No change",
                "claim": f"I paid ₹{quantity * 100} advance for {ref}",
                "question": f"what is the price of {name}?",
                "ambiguous_quantity": f"{quantity} or {quantity + 1} {name} for {when}",
                "ambiguous_time": f"{quantity} {name} for {day} evening",
                "conflict": f"cancel {ref} but keep it unchanged",
            }[op]
        text = f"{cue}, {phrase}, {extra}."
        yield {
            "language": lang, "operation": op, "text": text,
            "proposal": proposal, "original": original, "basket": expected, "pickup": expected_pickup,
            "repeat": text if op == "duplicate" else None,
        }


def check(case):
    op, text, proposal = case["operation"], case["text"], case["proposal"]
    if proposal:
        try:
            validated = validate_proposal(proposal, CATALOGUE)
        except HTTPException as error:
            return op == "invalid_reference" and error.status_code == 422
        if op == "invalid_reference":
            return False
        if "order_id" in validated and mentioned_order_number(text) != validated["order_id"]:
            return False
        if op == "cancel":
            return validated["intent"] == "cancel"
        if op == "duplicate":
            replay = json.loads(json.dumps(proposal))
            if case["repeat"] != text or request_digest(replay) != request_digest(proposal):
                return False
        basket = resolve_basket(validated, case["original"])
        return basket == case["basket"] and (
            case["pickup"] is None or resolve_pickup(text, REFERENCE).value == case["pickup"]
        )
    if op == "ambiguous_quantity":
        return bool(AMBIGUOUS_COUNT.search(text))
    if op == "ambiguous_time":
        return resolve_pickup(text, REFERENCE).value is None
    if op == "claim":
        return has_payment_claim_signal(text)
    if op in ("enquiry", "question"):
        return is_confirmation_enquiry(text)
    # Conflicting instructions are a challenge set. They have no automatic outcome.
    return None


def run(seed, count):
    start = perf_counter()
    seen, digest, samples = set(), sha256(), {}
    results = Counter()
    for case in generate(seed, count):
        raw = json.dumps(case, ensure_ascii=False, sort_keys=True).encode()
        digest.update(raw + b"\n")
        seen.add(case["text"])
        group = (case["language"], case["operation"])
        outcome = check(case)
        results[*group, str(outcome)] += 1
        samples.setdefault(group, case)
    rows = []
    for lang, op in sorted(samples):
        rows.append({"language": lang, "operation": op, "passed": results[lang, op, "True"],
                     "failed": results[lang, op, "False"], "unscored": results[lang, op, "None"]})
    return {
        "seed": seed, "generated": count, "distinct_texts": len(seen), "sha256": digest.hexdigest(),
        "scope": "Fictional mixed-script templates and deterministic rules. No model, audio or database calls.",
        "duration_seconds": round(perf_counter() - start, 3), "rows": rows,
        "samples": list(samples.values()),
        **{key: sum(row[key] for row in rows) for key in ("passed", "failed", "unscored")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=248)
    parser.add_argument("--count", type=int, default=110_000)
    parser.add_argument("--out", type=Path, default=Path(".cache/scenarios.json"))
    args = parser.parse_args()
    report = run(args.seed, args.count)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print({key: value for key, value in report.items() if key not in ("rows", "samples")})
    raise SystemExit(int(report["failed"] > 0))
