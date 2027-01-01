import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from helpers import START
from sqlalchemy import create_engine, make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from qumi import api
from qumi.api import create_app


@pytest.fixture
def database_url(tmp_path):
    url = os.getenv("QUMI_TEST_POSTGRES_URL")
    if not url:
        yield f"sqlite:///{tmp_path / 'desk.db'}"
        return
    engine = create_engine(url)
    schema = "qumi_test_" + uuid4().hex
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        yield make_url(url).update_query_dict({"options": f"-csearch_path={schema}"})
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()


@pytest.fixture
def desk(database_url, monkeypatch):
    monkeypatch.delenv("QUMI_WEBHOOK_SECRET", raising=False)
    monkeypatch.setattr(api, "today", lambda: START)
    app = create_app(database_url, b"demo-business-key")
    with TestClient(app, headers={"X-Qumi": "1"}) as client:
        yield client
