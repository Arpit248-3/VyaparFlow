"""Local message assistant. This module can only return an editable suggestion."""

import re
import unicodedata
from datetime import timedelta

from pydantic import Field

from .orders import Input, Line, dates


class Message(Input):
    text: str = Field(min_length=1, max_length=2000)


def message_date(text, start):
    text = text.casefold()
    match = re.search(r"\b(\d{4}-\d\d-\d\d)\b", text)
    if match:
        return match[1]
    days = re.search(r"\b(?:in|after) (\d+) days?\b", text)
    if days:
        offset = int(days[1]) if len(days[1]) <= 3 else 999
        return (start + timedelta(days=offset)).isoformat()
    for offset, pattern in [
        (2, r"\b(day after tomorrow|parso|parson|परसों)\b"),
        (1, r"\b(tomorrow|tmrw|tmr|kal|कल)\b"),
        (0, r"\b(today|aaj|आज)\b"),
    ]:
        if re.search(pattern, text):
            return (start + timedelta(days=offset)).isoformat()
    return None


def quick_parse(text, dishes):
    if re.search(
        r"\b(cancel|change|instead|remove|replace|don't|not)\b", text, re.IGNORECASE
    ):
        return []
    aliases = {
        "chocolate truffle cake": ["truffle cake", "chocolate cake", "truffle"],
        "chocolate cupcake": ["cupcake", "cup cake"],
        "classic brownie": ["brownie"],
    }
    names = {}
    for dish in dishes:
        name = dish["name"].casefold()
        names[name] = dish["id"]
        for alias in aliases.get(name, []):
            names.setdefault(alias, dish["id"])
    values = {
        "a": 1,
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "ek": 1,
        "do": 2,
        "teen": 3,
        "char": 4,
    }
    if not names:
        return []
    choices = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    numbers = "|".join(values)
    matches = re.finditer(
        rf"(?<![.\d])\b(\d{{1,3}}|{numbers})\s*(?:x\s*)?({choices})s?\b",
        text.casefold(),
    )
    items = {}
    for match in matches:
        quantity = int(match[1]) if match[1].isdigit() else values[match[1]]
        dish_id = names[match[2]]
        if not quantity or dish_id in items:
            return []
        items[dish_id] = quantity
    return [Line(dish_id=key, quantity=value) for key, value in items.items()]


def interpret(message, dishes, start):
    source = unicodedata.normalize("NFKC", message.text)
    day = message_date(source, start)
    items = quick_parse(source, dishes)
    question = None
    if not items:
        question = question or "Choose the dish and confirm the quantity."
    if day not in {d.isoformat() for d in dates(start)}:
        if day:
            question = "That date falls outside the booking window. Agree a new date with the customer."
        else:
            question = question or "Confirm a pickup date with the customer."
        day = None
    return {
        "items": items,
        "pickup_date": day,
        "question": question,
        "method": "Local matching",
    }
