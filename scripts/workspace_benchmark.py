"""Bounded, local, read-only workload on a disposable fictional bakery."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import database, main
from backend.config import settings


def run():
    settings.app_env = "test"
    settings.gemini_api_key = settings.groq_api_key = None
    settings.migration_database_url = None
    with TemporaryDirectory() as directory:
        url = "sqlite:///" + (Path(directory) / "bench.db").as_posix()
        settings.database_url = SecretStr(url)
        database.engine = database.make_engine(url)
        command.upgrade(Config("alembic.ini"), "head")
        sql = []

        @event.listens_for(database.engine, "before_cursor_execute")
        def start(_conn, _cursor, _statement, _params, context, _many):
            context.benchmark_start = perf_counter()

        @event.listens_for(database.engine, "after_cursor_execute")
        def end(_conn, _cursor, _statement, _params, context, _many):
            sql.append((perf_counter() - context.benchmark_start) * 1000)

        with TestClient(main.app, headers={"x-vyaparflow": "1"}) as client:
            client.post("/api/demo/sessions?sample_week=true").raise_for_status()
            client.get("/api/bakery").raise_for_status()
            sql.clear()

            def request(i):
                start_time = perf_counter()
                response = client.get("/api/week" if i % 2 else "/api/bakery")
                return response.status_code, (perf_counter() - start_time) * 1000

            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(request, range(40)))
            latency = sorted(row[1] for row in results)
            print(json.dumps({
                "requests": len(results), "workers": 4, "failures": sum(row[0] != 200 for row in results),
                "p50_ms": round(median(latency), 2), "p95_ms": round(latency[37], 2),
                "queries": len(sql), "median_query_ms": round(median(sql), 3),
            }))
        database.engine.dispose()


if __name__ == "__main__":
    run()
