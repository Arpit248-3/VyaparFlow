"""A separate fictional week for the demo. Never reset an existing workspace."""

from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from backend import finance
from backend.interpretation import IST
from backend.inventory import record, reserve, settle
from backend.models import Order, Payment, Product, Proposal, Thread, Turn

EXTRA = [
    ("vanilla", "Vanilla cake", 65000),
    ("pineapple", "Pineapple cake", 70000),
    ("strawberry", "Strawberry cake", 75000),
    ("forest", "Black forest cake", 85000),
    ("velvet", "Red velvet cake", 90000),
    ("coffee", "Coffee cake", 78000),
    ("belgian", "Belgian chocolate cake", 105000),
    ("blueberry", "Blueberry cake", 80000),
    ("butterscotch", "Butterscotch cake", 72000),
    ("vanilla-cup", "Vanilla cupcake", 7000),
    ("velvet-cup", "Red velvet cupcake", 9500),
    ("berry-cup", "Blueberry cupcake", 9000),
    ("walnut", "Walnut brownie", 10000),
    ("chip", "Chocolate chip cookie", 4500),
    ("double", "Double chocolate cookie", 5000),
    ("banana", "Banana bread", 35000),
    ("gift", "Assorted gift box", 60000),
]

# Customer, product, quantity, days before the current local day, inscription.
WEEK = [
    ("Leela", "vanilla", 1, 6, "Happy birthday Tara"),
    ("Kiran", "brownie", 6, 5, ""),
    ("Neha", "chip", 8, 5, ""),
    ("Rohan", "pineapple", 1, 4, "Congratulations"),
    ("Tara", "walnut", 4, 4, ""),
    ("Zoya", "banana", 1, 3, ""),
    ("Meera", "velvet", 1, 2, "Happy anniversary"),
    ("Ishaan", "double", 10, 2, ""),
    ("Dev", "strawberry", 1, 1, "Best wishes"),
    ("Riya", "gift", 1, 1, ""),
]


def seed_week(db: Session, shop: str):
    today = finance.local_day(finance.now())
    for index, (customer, sku, count, age, note) in enumerate(WEEK):
        product = db.get(Product, (shop, sku))
        booked = today - timedelta(days=age)
        pickup = today if customer == "Riya" else booked
        stamp = datetime.combine(booked, time(9, 0), IST).astimezone(UTC)
        slot = datetime.combine(pickup, time(17, index * 5)).isoformat(
            timespec="minutes"
        )
        thread = Thread(id=str(uuid4()), workspace_id=shop, customer=customer)
        db.add(thread)
        db.flush()
        pickup_time = datetime.fromisoformat(slot).strftime("%I:%M %p").lstrip("0")
        sources = [
            f"Could I book {count} × {product.name} for {pickup.strftime('%d %B')}?",
            (
                f"Main {pickup_time} par pickup karungi. Wahi order rakhiye."
                if index % 3 == 0 else f"I can collect at {pickup_time}. Does that work?"
            ),
            f"Please write {note}."
            if note
            else f"Please pack the {product.name.lower()} for a small family gathering.",
            f"Sent ₹{300 if customer == 'Riya' else product.price_paise * count // 100} for the order.",
        ]
        item = {
            "sku": sku,
            "quantity": count,
            "product": product.name,
            "unit_paise": product.price_paise,
        }
        for sequence, source in enumerate(sources):
            proposal = Proposal(
                id=str(uuid4()),
                workspace_id=shop,
                customer=customer,
                source=source,
                notes=note,
                created_at=stamp + timedelta(minutes=sequence * 10),
                status="approved",
                mode="manual",
                version=2,
                sku=sku,
                quantity=count,
                unit_paise=product.price_paise,
                pickup=slot,
            )
            db.add(proposal)
            db.flush()
            db.add(
                Turn(
                    proposal_id=proposal.id,
                    thread_id=thread.id,
                    workspace_id=shop,
                    intent=("order", "clarification", "clarification", "reported")[
                        sequence
                    ],
                    items=[item] if sequence == 0 else [],
                    evidence={"sample": True},
                )
            )
            if sequence == 0:
                order = Order(
                    id=str(uuid4()),
                    workspace_id=shop,
                    customer=customer,
                    proposal_id=proposal.id,
                    created_at=stamp,
                    product=product.name,
                    quantity=count,
                    items=[item],
                    total_paise=product.price_paise * count,
                    notes=note,
                    pickup=slot,
                    revision=1,
                )
                db.add(order)
                db.flush()
                reserve(db, order)
        amount = 30000 if customer == "Riya" else order.total_paise
        payment = Payment(
            id=str(uuid4()),
            workspace_id=shop,
            order_id=order.id,
            reference=f"sample-{index}",
            amount_paise=amount,
            status="verified",
            reported_at=stamp + timedelta(minutes=30),
            verified_at=stamp + timedelta(minutes=40),
            provider="OWNER_MANUAL_RECEIPT",
            currency="INR",
            payment_status="captured",
            verification_method="owner_manual",
        )
        db.add(payment)
        if customer != "Riya":
            consumed = settle(db, order, consume=True)
            record(
                db, shop, order.id, "sample-prep:" + order.id, "prepare", {},
                {"customer": customer, "consumed": consumed, "revision": 2},
                at=stamp + timedelta(hours=2),
            )
            order.stage = "fulfilled"
            order.revision = 4
        record(
            db,
            shop,
            order.id,
            "sample:" + order.id,
            "sample",
            {"date": booked.isoformat()},
            {"customer": customer, "stage": order.stage, "amount_paise": amount},
            at=stamp,
        )
    db.flush()
