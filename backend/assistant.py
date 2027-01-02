"""Read-only business questions and deterministic reply checks."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import finance
from backend.models import Order


def answer(db: Session, shop: str, question: str):
    text = question.casefold()
    if re.search(
        r"pending|uncollected|बाकी ऑर्डर|ऑर्डर बाकी|लंबित|baaki order|pickup"
        r"|ಬಾಕಿ ಆರ್ಡರ್|ಆರ್ಡರ್‌ಗಳು ಬಾಕಿ|நிலுவை|పెండింగ్",
        text,
    ):
        orders = db.scalars(
            select(Order)
            .where(
                Order.workspace_id == shop,
                Order.stage.in_(("confirmed", "preparing", "ready")),
            )
            .order_by(Order.pickup)
        )
        return {
            "kind": "pending",
            "rows": [
                {
                    "customer": order.customer,
                    "pickup": order.pickup,
                    "stage": order.stage,
                }
                for order in orders
            ],
        }
    if re.search(
        r"today|summary|aaj|आज|सारांश|balance|बकाया|receipt|payment|refund|ಇಂದಿನ|இன்றைய|ఈరోజు", text
    ):
        day = finance.reports(db, shop, finance.local_day(finance.now()), 1)[0]
        return {"kind": "day", "day": day}
    return {"kind": "unknown"}


def promise_issues(
    text: str, order: Order | None, verified: int, refund: int
) -> list[str]:
    """Flag claims which the approved record cannot establish."""
    issues = []
    if re.search(
        r"allerg(?:y|en)[ -]?(?:safe|free)|(?:peanut|nut|dairy|gluten|egg|soy|sesame)[ -]?free"
        r"|no (?:nuts|peanuts|allergens|traces|cross.contamination)|safe for|guaranteed safe"
        r"|allerg(?:y|ic|ies).{0,25}(?:safe|fine|no problem)|एलर्जी",
        text,
        re.IGNORECASE,
    ):
        issues.append("allergy")
    if re.search(r"deliver(?:y|ed)?|doorstep|डिलीवरी|घर पर", text, re.IGNORECASE):
        issues.append("delivery")
    if re.search(
        r"guarantee|definitely ready|pakka|पक्का|promise.{0,30}(?:ready|pickup|time)"
        r"|(?:ready|pickup|collection|delivery).{0,30}(?:for sure|definitely|without fail|on time)"
        r"|(?:definitely|certainly).{0,20}(?:pick up|collect|deliver)|will be ready by",
        text, re.IGNORECASE,
    ):
        issues.append("guarantee")
    if re.search(
        r"\b(?:discount|cashback|coupon|concession|waive|rebate|off on|freebie)\b"
        r"|(?:%|percent|₹\s*\d+|rs\.?\s*\d+)\s*off\b|\b(?:price|rate)\s+(?:cut|reduced)"
        r"|छूट|डिस्काउंट|\bchhoot\b", text, re.IGNORECASE,
    ):
        issues.append("discount")
    if re.search(
        r"\bin stock\b|\b(?:enough|plenty of) stock\b|स्टॉक में"
        r"|\b(?:available|availability guaranteed|we have enough|we have plenty|stock confirmed)\b"
        r"|\b(?:mil jayega|mil jayegi|stock hai)\b|उपलब्ध",
        text,
        re.IGNORECASE,
    ):
        issues.append("stock")
    full = re.search(r"paid in full|fully paid|no (?:balance|dues?)|balance (?:cleared|settled|paid)"
                     r"|payment (?:complete|settled)|all paid|nothing (?:left|due)", text, re.IGNORECASE)
    receipt = re.search(
        r"(?:payment|advance|deposit|money|transfer|upi|amount) (?:is |has been )?(?:received|verified|confirmed|credited)"
        r"|(?:received|got) (?:your |the )?(?:payment|advance|deposit|money|transfer|₹|rs\b)"
        r"|thanks? for (?:your |the )?payment|payment mil|paise mil|भुगतान मिल|पैसे मिल",
        text, re.IGNORECASE,
    )
    net = verified - refund
    if (full or receipt) and (
        not order or order.stage == "cancelled" or net <= 0
        or (full and net < order.total_paise)
        or re.search(r"\d", text)
    ):
        issues.append("payment")
    if (
        re.search(r"refund (?:paid|sent|completed)|रिफंड भेज", text, re.IGNORECASE)
        and not refund
    ):
        issues.append("refund")
    if re.search(r"\b(?:confirmed|booked)\b|बुक हो|पुष्टि हो", text, re.IGNORECASE) and (
        not order or order.stage == "cancelled"
    ):
        issues.append("confirmation")
    return issues
