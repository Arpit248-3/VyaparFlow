import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from qumi.api import create_app
from qumi.db import Customer, Dish, Order, make_engine, transaction


def test_legacy_work_survives_two_startups(database_url):
    key = b"demo-business-key"
    engine = make_engine(database_url)
    with engine.begin() as conn:
        for table in [Customer, Dish, Order]:
            table.__table__.create(conn)
        conn.execute(
            text(
                "CREATE TABLE order_lines (order_id INTEGER, dish_id INTEGER, "
                "dish_name VARCHAR, quantity INTEGER, price_paise INTEGER, "
                "time_units INTEGER, PRIMARY KEY(order_id, dish_id))"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE shop (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, "
                "default_capacity INTEGER NOT NULL, key_check VARCHAR NOT NULL)"
            )
        )
        conn.execute(
            text("INSERT INTO shop VALUES (1, 'Legacy', 22, :key)"),
            {"key": hashlib.sha256(key).hexdigest()},
        )
        conn.execute(
            text(
                "CREATE TABLE production_work (id INTEGER PRIMARY KEY, "
                "order_id INTEGER REFERENCES orders(id), dish_id INTEGER REFERENCES dishes(id), "
                "production_date DATE, stage VARCHAR, units INTEGER, materials JSON, complete BOOLEAN)"
            )
        )
    with transaction(engine, write=True) as db:
        for sql in [
            "INSERT INTO customers (id,name) VALUES ('a','Mira')",
            "INSERT INTO dishes (id,name,price_paise,time_units,version) VALUES (1,'Custom',900,3,1)",
            (
                "INSERT INTO orders (id,customer_id,customer_name,pickup_date,status,notes,request_key,request_digest,"
                "fingerprint,created_at) VALUES (1,'a','Mira','2027-01-31','confirmed','','legacy','digest','fp',CURRENT_TIMESTAMP)"
            ),
            "INSERT INTO order_lines VALUES (1,1,'Custom',1,900,3)",
            "INSERT INTO production_work VALUES (1,1,1,'2027-01-31','finish',3,'{}',FALSE)",
        ]:
            db.execute(text(sql))
    engine.dispose()
    for _ in range(2):
        with TestClient(create_app(database_url, key)) as client:
            data = client.get("/api/desk").raise_for_status().json()
            assert data["name"] == "Legacy" and not data["allow_expected_deliveries"]
            assert len(data["orders"]) == 1
            order = data["orders"][0]
            assert order["total_paise"] == 900
            assert len(order["work"]) == 1
            assert (
                order["work"][0]["slot_id"] is None and order["work"][0]["units"] == 3
            )
            foreign = inspect(client.app.state.engine).get_foreign_keys(
                "production_work"
            )
            assert any(fk["referred_table"] == "capacity_slots" for fk in foreign)
