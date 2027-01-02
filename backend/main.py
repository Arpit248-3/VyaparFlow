import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.catalogue_crm import catalogue_crm_router
from backend.config import settings
from backend.database import engine
from backend.mock_payments import mock_router, mock_webhook_router
from backend.models import (
    Action,
    Customer,
    Ingredient,
    Order,
    OwnerSession,
    Payment,
    PaymentWebhookEvent,
    Product,
    Proposal,
    Recipe,
    Refund,
    RequestBudget,
    Reservation,
    Thread,
    Turn,
    WhatsAppInboundEvent,
    Workspace,
    WorkspaceChannel,
)
from backend.orders import owner_authenticated, router, voice_stream_router
from backend.voice import speech_status_payload
from backend.whatsapp import whatsapp_router, whatsapp_webhook_router

logger = logging.getLogger("uvicorn.error")
app = FastAPI(
    title="VyaparFlow",
    docs_url="/api/docs" if settings.app_env == "local" else None,
    openapi_url="/api/openapi.json" if settings.app_env == "local" else None,
    redoc_url=None,
)


app.include_router(router)
app.include_router(mock_router)
if settings.app_env != "production":
    app.include_router(mock_webhook_router)
if settings.hosted_profile != "evaluator":
    app.include_router(voice_stream_router)
app.include_router(catalogue_crm_router)
if settings.hosted_profile != "evaluator":
    app.include_router(whatsapp_router)
    app.include_router(whatsapp_webhook_router)

MAX_API_BODY = 1536 * 1024
MAX_WHATSAPP_UPLOAD_BODY = 26 * 1024 * 1024


class LimitApiBody:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if (
            scope["type"] != "http"
            or not scope["path"].startswith("/api/")
            or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}
        ):
            await self.app(scope, receive, send)
            return

        limit = (
            MAX_WHATSAPP_UPLOAD_BODY
            if scope["path"] == "/api/integrations/whatsapp/import-chat"
            else MAX_API_BODY
        )
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > limit:
                response = JSONResponse({"detail": "Request is too large."}, status_code=413)
                await response(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        data: bytes | None = bytes(body)
        del body

        async def replay():
            nonlocal data
            if data is None:
                return await receive()
            message = {"type": "http.request", "body": data, "more_body": False}
            data = None
            return message

        await self.app(scope, replay, send)


app.add_middleware(LimitApiBody)


@app.middleware("http")
async def hosted_access(request: Request, call_next):
    if settings.hosted_profile == "owner":
        if not owner_authenticated(request.headers.get("authorization", "")):
            return JSONResponse(
                {"detail": "Owner authentication required."},
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="VyaparFlow owner"', "Cache-Control": "no-store"},
            )
    elif settings.hosted_profile == "evaluator" and request.url.path in (
        "/api/voice/transcribe", "/api/voice/qumi", "/api/demo/reset",
    ):
        return JSONResponse(
            {"detail": "Unavailable in the evaluator workspace."},
            status_code=403,
            headers={"Cache-Control": "no-store"},
        )
    return await call_next(request)


@app.middleware("http")
async def request_log(request: Request, call_next):
    request_id = uuid4().hex
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - redact unexpected failures at the HTTP boundary
        logger.error("request=%s failure=%s", request_id, type(exc).__name__)
        response = JSONResponse({"detail": "Request failed"}, status_code=500)
    response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store"
    logger.info(
        "request=%s method=%s status=%d",
        request_id,
        request.method,
        response.status_code,
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/speech/status")
def public_speech_status():
    return speech_status_payload()


@app.get("/api/ready")
def ready():
    try:
        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            for model in (
                RequestBudget,
                Workspace,
                Product,
                OwnerSession,
                Proposal,
                Order,
                Thread,
                Turn,
                Action,
                Ingredient,
                Recipe,
                Reservation,
                Payment,
                PaymentWebhookEvent,
                Refund,
                Customer,
                WorkspaceChannel,
                WhatsAppInboundEvent,
            ):
                connection.execute(select(model).limit(0))
            if revision == "0013" or (
                revision == "0012" and connection.dialect.name == "postgresql"
            ):
                return {"status": "ready"}
    except SQLAlchemyError as exc:
        logger.warning("readiness failure=%s", type(exc).__name__)
    return JSONResponse({"status": "unavailable"}, status_code=503)
