from datetime import date, timedelta
from uuid import uuid4

START = date(2027, 1, 30)


def basket(day=1, qty=1, phone="9876543210", dish_id=1, **extra):
    return dict(
        name="Mira",
        phone=phone,
        pickup_date=(START + timedelta(days=day)).isoformat(),
        request_key=str(uuid4()),
        items=[{"dish_id": dish_id, "quantity": qty}],
        **extra,
    )


def preview(client, payload):
    return client.post("/api/preview", json=payload).raise_for_status().json()


def place(client, payload, **extra):
    plan = preview(client, payload)
    return client.post("/api/orders", json={**payload, "quote": plan["quote"], **extra})


def state(client):
    return client.get("/api/desk").raise_for_status().json()


def eggs(client):
    return next(row for row in state(client)["inventory"] if row["name"] == "Eggs")


def stage(client, order, action):
    return client.post(f"/api/orders/{order}/stage", json={"action": action})
