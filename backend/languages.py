"""Language hints and source checks for bakery messages."""

import re
from typing import Literal
from unicodedata import decimal, normalize

Language = Literal["en", "hi", "hi-Latn", "kn", "ta", "te", "mr", "bn", "gu", "ml", "pa", "ur", "or", "as"]

SCRIPTS = {
    "gu": r"[\u0a80-\u0aff]",
    "ml": r"[\u0d00-\u0d7f]",
    "pa": r"[\u0a00-\u0a7f]",
    "ur": r"[\u0600-\u06ff]",
    "or": r"[\u0b00-\u0b7f]",
    "kn": r"[\u0c80-\u0cff]",
    "ta": r"[\u0b80-\u0bff]",
    "te": r"[\u0c00-\u0c7f]",
    "bn": r"[\u0980-\u09ff]",
}


def language_hint(source: str) -> Language | None:
    scripts = [language for language, pattern in SCRIPTS.items() if re.search(pattern, source)]
    if re.search(r"[\u0900-\u097f]", source):
        if scripts:
            return None
        if re.search("पाहिजे|हवे|उद्या|वाजता|मला", source):
            return "mr"
        if re.search("चाहिए|मुझे|बजे|दीजिए|कल", source):
            return "hi"
        return None
    if scripts:
        if scripts == ["bn"] and re.search(r"কাইলৈ|আজি|সন্ধিয়া|বিচাৰোঁ", source):
            return "as"
        return scripts[0] if len(scripts) == 1 else None
    if re.search(r"\b(?:aaj|kal|chahiye|baje|rakhna|karo|shaam)\b", source, re.IGNORECASE):
        return "hi-Latn"
    return None


def comparison_text(source: str) -> str:
    """Normalize only for matching. Evidence and inscriptions retain the original spelling."""
    return "".join(str(decimal(char)) if char.isdecimal() else char for char in normalize("NFC", source))


PRODUCTS = {
    "cupcake": r"ಕಪ್[\s\u200c\u200d]*ಕೇಕ್|கப்\s*கேக்|కప్\s*కేక్|কাপ\s*কেক|kap\s*kek",
    "brownie": r"ಬ್ರೌನಿ|பிரவுனி|బ్రౌనీ|ব্রাউনি|brauni",
    "cake-1": r"(?<![\d.])1\s*(?:ಕೆಜಿ|கிலோ|కిలో|কেজি|किलो)|(?:एक|ಒಂದು|ஒரு|ఒక|এক)\s*(?:ಕೆಜಿ|கிலோ|కిలో|কেজি|किलो)",
    "cake-15": r"1\.5\s*(?:ಕೆಜಿ|கிலோ|కిలో|কেজি|किलो)|दीड\s*किलो",
}
COUNTS = {
    1: "ಒಂದು|ஒரு|ఒక|एक|এক",
    2: "ಎರಡು|இரண்டு|రెండు|दोन|দুই|দুটো",
    3: "ಮೂರು|மூன்று|మూడు|तीन|তিন",
    4: "ನಾಲ್ಕು|நான்கு|నాలుగు|चार|চার",
    5: "ಐದು|ஐந்து|ఐదు|पाच|পাঁচ",
}

CLARIFY = {
    "en": "Please confirm the item, quantity, pickup date and time.",
    "hi": "कृपया सामान, मात्रा और पिकअप की तारीख व समय बताएं।",
    "hi-Latn": "Kripya item, quantity aur pickup ki date aur time batayein.",
    "kn": "ದಯವಿಟ್ಟು ಬೇಕಾದ ವಸ್ತು, ಪ್ರಮಾಣ ಮತ್ತು ತೆಗೆದುಕೊಳ್ಳುವ ದಿನಾಂಕ ಹಾಗೂ ಸಮಯವನ್ನು ತಿಳಿಸಿ.",
    "ta": "பொருள், எண்ணிக்கை, பெற்றுக்கொள்ளும் தேதி மற்றும் நேரத்தை உறுதிப்படுத்தவும்.",
    "te": "దయచేసి వస్తువు, పరిమాణం, తీసుకునే తేదీ మరియు సమయాన్ని నిర్ధారించండి.",
    "mr": "कृपया पदार्थ, संख्या आणि घेऊन जाण्याची तारीख व वेळ कळवा.",
    "bn": "অনুগ্রহ করে পণ্য, পরিমাণ এবং সংগ্রহের তারিখ ও সময় জানান।",
    "ml": "ഇനം, എണ്ണം, വാങ്ങുന്ന തീയതി, സമയം എന്നിവ സ്ഥിരീകരിക്കുക.",
    "gu": "કૃપા કરીને વસ્તુ, સંખ્યા અને લેવા આવવાની તારીખ અને સમય જણાવો.",
    "pa": "ਕਿਰਪਾ ਕਰਕੇ ਚੀਜ਼, ਗਿਣਤੀ ਅਤੇ ਲੈਣ ਦੀ ਤਾਰੀਖ ਤੇ ਸਮਾਂ ਦੱਸੋ।",
    "ur": "براہ کرم چیز، تعداد اور آرڈر لینے کی تاریخ اور وقت بتائیں۔",
    "or": "ଦୟାକରି ଦ୍ରବ୍ୟ, ପରିମାଣ ଏବଂ ନେବାର ତାରିଖ ଓ ସମୟ ଜଣାନ୍ତୁ।",
    "as": "অনুগ্ৰহ কৰি সামগ্ৰী, পৰিমাণ আৰু সংগ্ৰহৰ তাৰিখ আৰু সময় জনাওক।",
}
