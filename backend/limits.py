"""Fixed windows shared across workers. Charge before a provider can be called."""

from hashlib import sha256
from ipaddress import ip_address
from time import time

from fastapi import HTTPException, Request
from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from backend import database
from backend.config import settings
from backend.models import RequestBudget


def charge(request: Request, shop: str | None = None):
    now = int(time())
    path = request.scope["route"].path
    if shop is None:
        peer = request.client.host if request.client else "unknown"
        if settings.hosted_profile:
            # On Vercel the platform overwrites this header at the edge.
            # Invalid or absent values share the transport peer's budget.
            try:
                peer = ip_address(request.headers.get("x-vercel-forwarded-for", "")).compressed
            except ValueError:
                pass
        client = sha256(peer.encode()).hexdigest()
        limits = [(f"api:{client}", 60, 120, 1)]
        if path == "/api/demo/sessions":
            limits.append((f"demo:{client}", 3600, 10, 1))
            if settings.hosted_profile == "evaluator":
                limits.append(("demo:evaluator:global", 86400, 80, 1))
    else:
        # A message can use two Gemini attempts and one Groq fallback.
        cost = 1 if path == "/api/voice/transcribe" else 3
        if (cost == 1 and settings.speech_provider != "gemini" and settings.groq_api_key
                and settings.gemini_speech_fallback and settings.gemini_api_key):
            cost = 2
        limits = [(f"ai:{shop}", 60, 12, cost), ("ai:global", 86400, 600, cost)]

    table = RequestBudget.__table__
    engine = database.engine
    insert = sqlite_insert if engine.dialect.name == "sqlite" else pg_insert
    try:
        with engine.begin() as connection:
            for bucket, window, maximum, cost in limits:
                expiry = (now // window + 1) * window
                statement = insert(table).values(bucket=bucket, expires_at=expiry, used=cost)
                expired = table.c.expires_at <= now
                result = connection.execute(statement.on_conflict_do_update(
                    index_elements=[table.c.bucket],
                    set_={
                        "expires_at": expiry,
                        "used": case((expired, cost), else_=table.c.used + cost),
                    },
                    where=or_(expired, (table.c.expires_at == expiry) & (table.c.used + cost <= maximum)),
                ).returning(table.c.used))
                if result.scalar_one_or_none() is None:
                    raise HTTPException(
                        429, f"Request limit reached. Try again in {expiry - now} seconds.",
                        headers={"Retry-After": str(expiry - now)},
                    )
            if path == "/api/demo/sessions":
                expired = select(table.c.bucket).where(table.c.expires_at <= now).limit(50)
                connection.execute(delete(table).where(
                    table.c.bucket.in_(expired), table.c.expires_at <= now,
                ))
    except SQLAlchemyError:
        raise HTTPException(503, "Request checks unavailable. Try again shortly.") from None
