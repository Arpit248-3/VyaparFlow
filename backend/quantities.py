"""Normalize number words before detecting alternatives. Preserve transcript offsets."""

import re
from dataclasses import dataclass
from functools import cache
from unicodedata import normalize

from indic_numtowords import num2words, supported_langs

# Speech spellings missing from the native-script library. These are synonyms,
# independent of which values may occur together or in what order.
ALIASES = {
    "एक": "ek",
    "दो": "do",
    "तीन": "teen tin tine tyn",
    "चार": "chaar char",
    "पाँच": "paanch panch पांच",
    "छः": "chhe che chhah chah छह",
    "सात": "saat",
    "आठ": "aath",
    "नौ": "nau naun",
    "दस": "das",
    "ಒಂದು": "ondu",
    "ಎರಡು": "eradu",
    "ಮೂರು": "mooru",
    "ನಾಲ್ಕು": "naalku",
    "ಐದು": "aidu",
    "ஆறு": "aaru",
    "ஏழு": "ezhu",
    "எட்டு": "ettu",
    "ஒன்பது": "onbadhu",
    "பத்து": "pathu",
    "ஒன்று": "ஒரு oru ondru",
    "இரண்டு": "irandu rendu",
    "மூன்று": "moonu moondru",
    "நான்கு": "naalu naangu",
    "ஐந்து": "aindhu anju",
    "ఒకటి": "ఒక oka okati",
    "మూడు": "moodu",
    "నాలుగు": "nalugu",
    "ఏడు": "edu",
    "ఎనిమిది": "enimidi",
    "తొమ్మిది": "tommidi",
    "పది": "padi",
    "ಏಳು": "elu",
    "ಎಂಟು": "entu",
    "ಒಂಬತ್ತು": "ombattu",
    "ಹತ್ತು": "hattu",
    "দুই": "দুটো",
    "ഒന്ന്": "ഒരു",
    "پاںچ": "پانچ",
    "چھے": "چھ",
    "ਇੱਕ": "ਇਕ",
}
CONNECTORS = (
    "or ya अथवा या किंवा किवा ಅಥವಾ athava athva அல்லது allathu alladhu లేదా leda "
    "বা অথবা কিংবা અથવા അല്ലെങ്കിൽ ਜਾਂ یا ଅଥବା କିମ୍ବା নে أو"
)
WORD = re.compile(r"\d+|[^\W\d_][\w\u0900-\u0dff\u064b-\u065f]*")
JOIN = "|".join(sorted(CONNECTORS.split(), key=len, reverse=True))
# Only normalized numbers enter this rule. Preserve dates and explicit corrections.
RUN = re.compile(
    rf"(?<!\w)(?<!\d[-./])(?!\d+[-/]\d+[-/]\d+)(?!(?<=\bfrom\s)\d+\s+to\s+\d+)"
    rf"\d++(?:(?:\s*+(?:{JOIN}|to|[-–/]|[,،](?=\s))\s*+|\s++)\d++)++"
    r"(?!\w)(?![-./]\d)|\bduolingo\b",  # Historical ASR failure without reliable values.
    re.IGNORECASE,
)
NUMERIC_FIELD = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*(?!\w)")


def canonical(text):
    return normalize("NFC", text.casefold())


@cache
def vocabulary():
    # Qumi bounds item quantities at 999. Digit inputs are not limited here.
    numbers = {}
    for language in supported_langs:
        for value in range(1, 1000):
            for phrase in num2words(value, lang=language, variations=True):
                key = canonical(" ".join(phrase.split()))
                numbers[key] = str(value)
                if language == "en":
                    numbers[key.replace(" and ", " ")] = str(value)
    for native, spellings in ALIASES.items():
        for spelling in spellings.split():
            numbers[canonical(spelling)] = numbers[canonical(native)]
    return numbers, max(len(key.split()) for key in numbers)


def fused(word, numbers):
    # ASR can concatenate a conjunction with either or both number words.
    for split in re.finditer(JOIN, word):
        left, right = word[: split.start()], word[split.end() :]
        if right in numbers and (not left or left in numbers):
            return (numbers[left] + " " if left else "") + "or " + numbers[right]
    return word


def normalize_numbers(text):
    numbers, width = vocabulary()
    tokens = list(WORD.finditer(text))
    normalized, spans = [], []

    def append(value, start, end):
        normalized.append(value)
        spans.extend([(start, end)] * len(value))

    i = cursor = 0
    while i < len(tokens):
        token = tokens[i]
        for pos in range(cursor, token.start()):
            append(text[pos], pos, pos + 1)
        word = canonical(token.group())
        cursor = token.end()
        i += 1
        if word.isdecimal():
            value = "".join(str(int(ch)) for ch in word)
        else:
            # Longest valid phrase first, e.g. "forty two" is a single value.
            value = numbers.get(word)
            phrase = word
            for j in range(i, min(len(tokens), i + width - 1)):
                gap = text[tokens[j - 1].end() : tokens[j].start()]
                if not gap.isspace() and gap != "-":
                    break
                phrase += " " + canonical(tokens[j].group())
                if phrase in numbers:
                    value, cursor, i = numbers[phrase], tokens[j].end(), j + 1
            if value is None:
                value = fused(word, numbers)
        append(value, token.start(), cursor)
    for pos in range(cursor, len(text)):
        append(text[pos], pos, pos + 1)
    return "".join(normalized), spans


@dataclass(frozen=True)
class Alternative:
    text: str
    choices: list[int]
    adjacent: bool


def alternatives(text, normalized, spans):
    for match in RUN.finditer(normalized):
        # A single fractional measurement is not a choice between item counts.
        if "/" in match.group() and re.match(
            r"\s*(?:kg|g|ml|litres?|kilos?|किलो)\b", normalized[match.end() :], re.IGNORECASE
        ):
            continue
        start, end = spans[match.start()][0], spans[match.end() - 1][1]
        digits = re.findall(r"\d+", match.group())
        values = {int(v) for v in digits if len(v) <= 3}
        safe = len(digits) <= 8 and all(len(v) <= 3 for v in digits) and 0 not in values
        yield Alternative(
            text[start:end],
            sorted(values) if safe and len(values) > 1 else [],
            adjacent=bool(re.fullmatch(r"\d+(?:\s+\d+)+", match.group())),
        )


class QuantityDetector:
    def search(self, text):
        return next(alternatives(text, *normalize_numbers(text)), None)


AMBIGUOUS_COUNT = QuantityDetector()
