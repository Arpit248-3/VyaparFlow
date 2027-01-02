"""Resolve supported pickup expressions from the customer's original words."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from unicodedata import decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    IST = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")

RELATIVE = {
    "today": 0, "aaj": 0, "आज": 0, "ಇಂದು": 0, "இன்று": 0, "ఈరోజు": 0,
    "tomorrow": 1, "kal": 1, "कल": 1, "ನಾಳೆ": 1, "நாளை": 1, "రేపు": 1,
    "day after tomorrow": 2, "parso": 2, "परसों": 2, "ಪರಶು": 2, "நாளை மறுநாள்": 2, "ఎల్లుండి": 2,
    "उद्या": 1, "आजचा": 0, "আজ": 0, "আগামীকাল": 1, "পরশু": 2,
    "naale": 1, "naalai": 1, "repu": 1, "udya": 1, "agamikal": 1,
    "നാളെ": 1, "કાલે": 1, "kaale": 1,
    "ਭਲਕੇ": 1, "bhalke": 1, "آنے والے کل": 1,
    "ଆସନ୍ତାକାଲି": 1, "asantakali": 1, "কাইলৈ": 1, "kailoi": 1,
}
PAST = re.compile(
    r"(?<!\w)(?:yesterday|day before yesterday|last week|pichle|pichhli|बीते|पिछले|था|थी|थे|ನಿನ್ನೆ|நேற்று|నిన్న)(?!\w)",
    re.IGNORECASE,
)
INEXACT = re.compile(
    r"\b(?:not|never)\s+(?:at|on|before|after)\b|\b(?:around|before|after)\s+[0-9]{1,2}(?=[:\s])|बजे\s+नहीं",
    re.IGNORECASE,
)
MONTH_NAMES = [
    ("january", "जनवरी"), ("february", "फरवरी"), ("march", "मार्च"), ("april", "अप्रैल"),
    ("may", "मई"), ("june", "जून"), ("july", "जुलाई"), ("august", "अगस्त"),
    ("september", "सितंबर"), ("october", "अक्टूबर"), ("november", "नवंबर"), ("december", "दिसंबर"),
]
MONTHS = {alias: number for number, (name, hindi) in enumerate(MONTH_NAMES, 1) for alias in (name, name[:3], hindi)}
WEEKDAY_NAMES = [
    ("monday", "सोमवार"), ("tuesday", "मंगलवार"), ("wednesday", "बुधवार"), ("thursday", "गुरुवार"),
    ("friday", "शुक्रवार"), ("saturday", "शनिवार"), ("sunday", "रविवार"),
]
WEEKDAYS = {alias: day for day, names in enumerate(WEEKDAY_NAMES) for alias in names}
PERIODS = {
    "सकाळी": "am", "संध्याकाळी": "pm", "সকাল": "am", "বিকেল": "pm", "সন্ধ্যা": "pm",
    "beligge": "am", "sanje": "pm", "kaalai": "am", "maalai": "pm", "udayam": "am", "sayantram": "pm",
    "morning": "am", "subah": "am", "सुबह": "am", "ಬೆಳಿಗ್ಗೆ": "am", "காலை": "am", "ఉదయం": "am",
    "afternoon": "pm", "dopahar": "pm", "दोपहर": "pm", "ಮಧ್ಯಾಹ್ನ": "pm", "மதியம்": "pm", "మధ్యాహ్నం": "pm",
    "evening": "pm", "shaam": "pm", "sham": "pm", "शाम": "pm", "ಸಂಜೆ": "pm", "மாலை": "pm", "సాయంత్రం": "pm",
    "night": "pm", "raat": "pm", "रात": "pm",
    "വൈകുന്നേരം": "pm", "വൈകിട്ട്": "pm", "രാവിലെ": "am",
    "સાંજે": "pm", "સવારે": "am", "ਸ਼ਾਮ": "pm", "ਸਵੇਰੇ": "am",
    "شام": "pm", "صبح": "am", "ସନ୍ଧ୍ୟା": "pm", "ସକାଳ": "am",
    "সন্ধিয়া": "pm", "পুৱা": "am", "vaikittu": "pm", "saanje": "pm",
}


def choices(words):
    return "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))


# Combining vowel signs are not matched by Python's \w. They can join
# syllables inside a product name, such as the "कल" in "चॉकलेट".
WORD = r"\w\u064b-\u065f\u0900-\u0dff\u200c\u200d"
DATE = re.compile(
    rf"(?<![{WORD}-])(?:(?P<iso>[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})"
    rf"|(?P<day>[0-9]{{1,2}})(?:st|nd|rd|th)?\s+(?P<month>{choices(MONTHS)})(?:\s+(?P<year>[0-9]{{4}}))?"
    rf"|(?P<relative>{choices(RELATIVE)})|(?:(?P<next>next)\s+)?(?P<weekday>{choices(WEEKDAYS)}))(?![{WORD}-])", re.IGNORECASE,
)
SPOKEN_HOURS = {
    word: hour for hour, words in enumerate((
        "one|ek|एक|ಒಂದು|ஒரு|ఒక|এক",
        "two|do|दो|ಎರಡು|இரண்டு|రెండు|দুই|दोन",
        "three|teen|तीन|ಮೂರು|மூன்று|మూడు|তিন",
        "four|chaar|चार|ನಾಲ್ಕು|நான்கு|నాలుగు|চার",
        "five|paanch|panch|पाँच|पांच|ಐದು|ஐந்து|ఐదు|পাঁচ|पाच",
        "six|chhe|छह|ಆರು|ஆறு|ఆరు|ছয়|सहा",
        "seven|saat|सात|ಏಳು|ஏழு|ఏడు|সাত",
        "eight|aath|आठ|ಎಂಟು|எட்டு|ఎనిమిది|আট",
        "nine|nau|नौ|ಒಂಬತ್ತು|ஒன்பது|తొమ్మిది|নয়",
        "ten|das|दस|ಹತ್ತು|பத்து|పది|দশ",
        "eleven|gyaarah|ग्यारह",
        "twelve|baarah|बारह",
    ), 1) for word in words.split("|")
}
DAYPART = choices(PERIODS)
TIME = re.compile(
    rf"(?<![\w.:/+-])(?:(?P<special>noon|midnight|मध्यरात्रि)(?!\w)|"
    rf"(?:(?P<before>{DAYPART})[ \t]+)?(?:(?P<at>at)[ \t]+)?"
    rf"(?P<hour>[0-9]{{1,2}}|{choices(SPOKEN_HOURS)})(?::(?P<minute>[0-9]+))?"
    r"(?:[ \t]*(?P<meridiem>[ap]\.?m\.?)(?!\w))?"
    r"(?:[ \t]*(?P<marker>baje|बजे|ಗಂಟೆಗೆ|மணிக்கு|గంటలకు|वाजता|টায়|টায়|gantege|manikku|gantalaku)(?!\w))?"
    rf"(?:[ \t]+(?:in the[ \t]+)?(?P<after>{DAYPART}))?(?!(?:[{WORD}:/+-]|\.[0-9])))", re.IGNORECASE,
)


@dataclass(frozen=True)
class Pickup:
    status: Literal["resolved", "missing", "ambiguous", "invalid", "past", "too_soon"]
    value: str | None = None
    quote: str | None = None
    specified: bool = False

    @property
    def iso_ist(self) -> str | None:
        return f"{self.value}:00+05:30" if self.value else None

    @property
    def clarification_required(self) -> bool:
        return self.status != "resolved"


def business_clock(reference: datetime) -> str:
    return f"Business reference clock: {reference.astimezone(IST).isoformat(timespec='minutes')} in Asia/Kolkata. "


def clock_time(match: re.Match) -> time | None:
    if special := match["special"]:
        return time(12 if special.lower() == "noon" else 0)
    # In "kal evening 2 brownies" the number can be an item count.
    # Require a clock cue before treating a number followed by a word as an hour.
    if (
        match["before"]
        and not any(match[key] for key in ("at", "minute", "meridiem", "marker"))
        and re.match(r"\s+[^\W\d_]", match.string[match.end():])
    ):
        return None
    raw_hour = match["hour"]
    hour = int(raw_hour) if raw_hour.isascii() and raw_hour.isdigit() else SPOKEN_HOURS[raw_hour.lower()]
    minute = int(match["minute"] or 0)
    if hour > 23 or minute > 59 or (match["minute"] and len(match["minute"]) != 2):
        raise ValueError("Invalid clock time")
    periods = {PERIODS[word.lower()] for word in (match["before"], match["after"]) if word}
    if match["meridiem"]:
        periods.add(match["meridiem"][0].lower() + "m")
        if not 1 <= hour <= 12:
            raise ValueError("Invalid 12-hour clock")
    if len(periods) > 1:
        return None
    if periods:
        period = next(iter(periods))
        if 1 <= hour <= 12:
            if hour == 12 and period == "am" and not match["meridiem"]:
                return None
            hour = hour % 12 + (12 if period == "pm" else 0)
        elif (hour < 12) != (period == "am"):
            return None
    elif 1 <= hour <= 12 and (not match["minute"] or not raw_hour.startswith("0")):
        return None
    return time(hour, minute)


def pickup_window(pickup: datetime, reference: datetime, notice_minutes: int) -> Literal["past", "too_soon"] | None:
    if pickup <= reference:
        return "past"
    if pickup < reference + timedelta(minutes=notice_minutes):
        return "too_soon"
    return None


def resolve_pickup(source: str, reference: datetime, notice_minutes: int = 0) -> Pickup:
    now = reference.astimezone(IST)
    # Decimal digits normalize one character at a time so evidence offsets stay exact.
    text = "".join(str(digit) if (digit := decimal(char, None)) is not None else char for char in source)
    dates = list(DATE.finditer(text))
    clocks = [match for match in TIME.finditer(text) if any((
        match["special"], match["at"], match["minute"], match["meridiem"], match["marker"], match["before"], match["after"],
    ))]
    # A word such as Monday can delimit either a standalone date or an explicit date.
    weekdays = [match for match in dates if match["weekday"]]
    days = set()
    try:
        for match in dates:
            if match["iso"]:
                days.add(date.fromisoformat(match["iso"]))
            elif match["day"]:
                month_num = MONTHS[match["month"].lower()]
                day_num = int(match["day"])
                if match["year"]:
                    days.add(date(int(match["year"]), month_num, day_num))
                else:
                    inferred = date(now.year, month_num, day_num)
                    if (now.date() - inferred).days > 180:
                        inferred = date(now.year + 1, month_num, day_num)
                    days.add(inferred)
            elif match["relative"]:
                days.add(now.date() + timedelta(days=RELATIVE[match["relative"].lower()]))
        hours = {clock_time(match) for match in clocks}
    except ValueError:
        return Pickup("invalid", specified=True)
    if PAST.search(text) and (dates or clocks):
        return Pickup("ambiguous" if dates else "past", specified=True)
    if clocks and INEXACT.search(text):
        return Pickup("ambiguous", specified=True)
    if weekdays:
        week_days = {WEEKDAYS[match["weekday"].lower()] for match in weekdays}
        if len(week_days) != 1 or re.search(r"\b(?:last|previous)\s+\w*day\b", text, re.IGNORECASE):
            return Pickup("ambiguous", specified=True)
        weekday = next(iter(week_days))
        if any(match["next"] for match in weekdays):
            next_day = now.date() + timedelta(days=(weekday - now.weekday()) % 7 or 7)
            if days and days != {next_day}:
                return Pickup("ambiguous", specified=True)
            days.add(next_day)
        if days and any(day.weekday() != weekday for day in days):
            return Pickup("ambiguous", specified=True)
        if not days:
            offset = (weekday - now.weekday()) % 7
            if not offset:
                return Pickup("ambiguous", specified=True)
            days.add(now.date() + timedelta(days=offset))
    if len(days) > 1 or len(hours) > 1 or None in hours:
        return Pickup("ambiguous", specified=True)
    if not days or not hours:
        return Pickup("missing", specified=bool(dates or clocks))
    pickup = datetime.combine(next(iter(days)), next(iter(hours)), tzinfo=IST)
    if problem := pickup_window(pickup, now, notice_minutes):
        return Pickup(problem, specified=True)
    evidence = dates + clocks
    quote = source[min(match.start() for match in evidence):max(match.end() for match in evidence)]
    return Pickup("resolved", pickup.strftime("%Y-%m-%dT%H:%M"), quote, True)
