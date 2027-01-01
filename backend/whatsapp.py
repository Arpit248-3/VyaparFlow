"""Pluggable free WhatsApp ingestion & scraping adapters + Inbox workflow."""

import hmac
import io
import json
import logging
import re
from base64 import b64encode
from datetime import datetime
from email.parser import BytesParser
from email.policy import default as email_policy
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import database, finance, orders, qumi_bridge, voice
from backend.config import settings
from backend.models import (
    Customer,
    Product,
    Proposal,
    Thread,
    Turn,
    WhatsAppInboundEvent,
    Workspace,
    WorkspaceChannel,
)
from backend.pickup import IST

logger = logging.getLogger("uvicorn.error")

Db = Annotated[Session, Depends(database.session)]

MEDIA_ROOT = Path(".cache/whatsapp_media").resolve()
MAX_MEDIA_BYTES = 25 * 1024 * 1024
MAX_EXPORT_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
ALLOWED_AUDIO_MIMES = {
    "audio/ogg": ".ogg",
    "audio/opus": ".opus",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/webm": ".webm",
    "audio/wav": ".wav",
    "audio/amr": ".amr",
    "audio/aac": ".aac",
}
VOICE_TRANSCRIBE_MIMES = {"audio/ogg", "audio/webm", "audio/wav"}
DIRECTIONAL_MARKS_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
ANDROID_LINE_RE = re.compile(
    r"^(\d{1,2}/\d{1,2}/\d{2,4}),\s+(\d{1,2}:\d{2}(?:[\s\u202f]*[ap]m)?)\s+-\s+(.*)$",
    re.IGNORECASE,
)
IOS_LINE_RE = re.compile(
    r"^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s+(\d{1,2}:\d{2}(?::\d{2})?(?:[\s\u202f]*[ap]m)?)\]\s+(.*)$",
    re.IGNORECASE,
)
ATTACHMENT_RE = re.compile(
    r"(?:<attached:\s*([^>]+)>|([^\s<>]+\.(?:opus|ogg|wav|webm|mp3|m4a))\s*\(file attached\))",
    re.IGNORECASE,
)
SYSTEM_LINE_PATTERNS = (
    "messages and calls are end-to-end encrypted",
    "security code changed",
    "security code with",
    "tap to learn more",
)

whatsapp_router = APIRouter(prefix="/api/integrations/whatsapp", dependencies=[Depends(orders.protect_write)])
whatsapp_webhook_router = APIRouter(prefix="/api/integrations/whatsapp")


def normalize_indian_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if "@" in cleaned:
        user, domain = cleaned.split("@", 1)
        if domain.casefold() == "lid":
            return None
        cleaned = user
    digits = re.sub(r"\D", "", cleaned)
    if not digits:
        return None
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return "91" + digits
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return digits
    if 10 <= len(digits) <= 15:
        return digits
    return None


def normalize_external_id(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    return cleaned[:120] if cleaned else None


def ist_iso_from_timestamp(ts_value: str | float | None) -> str:
    if ts_value is not None:
        try:
            dt = datetime.fromtimestamp(float(ts_value), tz=IST)
            return dt.isoformat(timespec="seconds")
        except (ValueError, TypeError, OSError):
            pass
    return finance.now().astimezone(IST).isoformat(timespec="seconds")


def parse_export_datetime(date_str: str, time_str: str) -> str:
    clean_time = re.sub(r"(?i)(\d)\s*([ap]m)$", r"\1 \2", time_str.replace("\u202f", " ").strip().upper())
    for dfmt in ("%d/%m/%y", "%d/%m/%Y", "%m/%d/%y", "%m/%d/%Y"):
        for tfmt in ("%I:%M %p", "%I:%M:%S %p", "%H:%M", "%H:%M:%S"):
            try:
                parsed = datetime.strptime(f"{date_str} {clean_time}", f"{dfmt} {tfmt}")
                return parsed.replace(tzinfo=IST).isoformat(timespec="seconds")
            except ValueError:
                continue
    return finance.now().astimezone(IST).isoformat(timespec="seconds")


def resolve_webhook_workspace(db: Session, phone_number_id: str | None = None, session_name: str | None = None) -> str:
    if phone_number_id:
        bound = db.scalar(
            select(WorkspaceChannel.workspace_id).where(
                WorkspaceChannel.meta_phone_number_id == phone_number_id,
                WorkspaceChannel.webhook_active.is_(True),
            )
        )
        if bound:
            return bound
    if session_name:
        bound = db.scalar(
            select(WorkspaceChannel.workspace_id).where(
                WorkspaceChannel.waha_session == session_name,
                WorkspaceChannel.webhook_active.is_(True),
            )
        )
        if bound:
            return bound
    if settings.whatsapp_default_workspace_id:
        ws = db.get(Workspace, settings.whatsapp_default_workspace_id)
        if ws:
            return ws.id
    active = db.scalar(
        select(WorkspaceChannel.workspace_id)
        .where(WorkspaceChannel.webhook_active.is_(True))
        .order_by(WorkspaceChannel.updated_at.desc())
        .limit(1)
    )
    if active:
        return active
    raise HTTPException(404, "No bakery workspace is bound for WhatsApp webhooks.")


def match_or_create_customer(
    db: Session,
    shop: str,
    phone_normalized: str | None,
    external_id: str | None,
    display_name: str | None,
) -> tuple[Customer, Thread]:
    customer = None
    if phone_normalized:
        customer = db.scalar(
            select(Customer).where(
                Customer.workspace_id == shop,
                Customer.phone_normalized == phone_normalized,
            )
        )
    if customer is None and external_id:
        customer = db.scalar(
            select(Customer).where(
                Customer.workspace_id == shop,
                Customer.external_id == external_id,
            )
        )
    clean_name = (display_name or "").strip()[:80]
    if customer is None:
        fallback_name = clean_name or phone_normalized or external_id or "WhatsApp Customer"
        customer = Customer(
            id=str(uuid4()),
            workspace_id=shop,
            name=fallback_name[:80],
            phone_normalized=phone_normalized,
            external_id=external_id,
        )
        db.add(customer)
        db.flush()
    else:
        if phone_normalized and not customer.phone_normalized:
            customer.phone_normalized = phone_normalized
        if external_id and not customer.external_id:
            customer.external_id = external_id
        if clean_name and customer.name in (phone_normalized, external_id, "WhatsApp Customer"):
            customer.name = clean_name

    # Reuse existing WhatsApp thread only for this verified customer (never merge distinct identities sharing a display name).
    existing_thread_id = db.scalar(
        select(WhatsAppInboundEvent.linked_thread_id)
        .where(
            WhatsAppInboundEvent.workspace_id == shop,
            WhatsAppInboundEvent.linked_customer_id == customer.id,
            WhatsAppInboundEvent.linked_thread_id.is_not(None),
        )
        .order_by(WhatsAppInboundEvent.created_at.desc())
        .limit(1)
    )
    thread = db.get(Thread, existing_thread_id) if existing_thread_id else None
    if thread is None and not phone_normalized and not external_id:
        candidate = db.scalar(
            select(Thread).where(Thread.workspace_id == shop, Thread.customer == customer.name).limit(1)
        )
        if candidate is not None:
            conflict = db.scalar(
                select(WhatsAppInboundEvent.id).where(
                    WhatsAppInboundEvent.workspace_id == shop,
                    WhatsAppInboundEvent.linked_thread_id == candidate.id,
                    WhatsAppInboundEvent.linked_customer_id != customer.id,
                ).limit(1)
            )
            if conflict is None:
                thread = candidate
    if thread is None:
        thread = Thread(id=str(uuid4()), workspace_id=shop, customer=customer.name[:80])
        db.add(thread)
        db.flush()
    return customer, thread


def safe_media_save(shop: str, data: bytes, mime: str) -> str:
    if len(data) > MAX_MEDIA_BYTES:
        raise HTTPException(413, "Media attachment exceeds 25 MB limit.")
    ext = ALLOWED_AUDIO_MIMES.get(mime)
    if not ext:
        raise HTTPException(415, "Unsupported audio media type.")
    safe_shop = re.sub(r"[^a-zA-Z0-9_-]", "", shop)
    shop_dir = (MEDIA_ROOT / safe_shop).resolve()
    if not shop_dir.is_relative_to(MEDIA_ROOT):
        raise HTTPException(400, "Invalid media storage path.")
    shop_dir.mkdir(parents=True, exist_ok=True)
    target = (shop_dir / f"{uuid4().hex}{ext}").resolve()
    if not target.is_relative_to(shop_dir):
        raise HTTPException(400, "Invalid media filename.")
    target.write_bytes(data)
    return str(target.relative_to(MEDIA_ROOT.parent))


def transcribe_media_bytes(db: Session, shop: str, data: bytes, mime: str) -> str | None:
    norm_mime = mime.split(";", 1)[0].strip().casefold()
    if norm_mime not in VOICE_TRANSCRIBE_MIMES or len(data) > 1048576:
        return None
    if not (settings.groq_api_key or settings.gemini_api_key or settings.wispr_flow_api_key):
        return None
    catalogue_names = list(db.scalars(select(Product.name).where(Product.workspace_id == shop)))
    try:
        result = voice.transcribe(
            voice.Audio(audio=b64encode(data).decode(), mime=norm_mime, language="auto"),
            catalogue_names,
        )
        return result.transcript
    except HTTPException:
        return None


def download_meta_audio(media_id: str) -> tuple[bytes, str]:
    token = settings.whatsapp_access_token.get_secret_value() if settings.whatsapp_access_token else ""
    if not token.strip():
        raise HTTPException(503, "WHATSAPP_ACCESS_TOKEN not configured for media download.")
    headers = {"Authorization": f"Bearer {token}"}

    def fetch_url() -> tuple[str, str]:
        meta_resp = httpx.get(
            f"https://graph.facebook.com/v21.0/{media_id}",
            headers=headers,
            timeout=10,
            follow_redirects=False,
        )
        if meta_resp.status_code != 200:
            raise HTTPException(502, "Failed to look up Meta media URL.")
        info = meta_resp.json()
        url = info.get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise HTTPException(502, "Invalid Meta media URL.")
        mime = str(info.get("mime_type") or "audio/ogg").split(";", 1)[0].strip().casefold()
        return url, mime

    url, mime = fetch_url()
    if mime not in ALLOWED_AUDIO_MIMES:
        raise HTTPException(415, "Unsupported Meta audio MIME type.")
    dl = httpx.get(url, headers=headers, timeout=15, follow_redirects=False)
    if dl.status_code in (401, 403, 410):
        # Meta media URLs expire after ~5 minutes; refresh once by media ID.
        url, mime = fetch_url()
        dl = httpx.get(url, headers=headers, timeout=15, follow_redirects=False)
    if dl.status_code != 200:
        raise HTTPException(502, "Failed to download Meta media.")
    if len(dl.content) > MAX_MEDIA_BYTES:
        raise HTTPException(413, "Meta audio exceeds 25 MB limit.")
    return dl.content, mime


def run_event_ai_extraction(db: Session, event_id: str) -> None:
    event = db.get(WhatsAppInboundEvent, event_id)
    if not event or event.linked_proposal_id:
        return
    text = (event.transcript_text or event.raw_text or "").strip()
    if not text:
        event.processing_status = "clarification_needed"
        db.commit()
        return
    thread = db.get(Thread, event.linked_thread_id) if event.linked_thread_id else None
    customer_name = thread.customer if thread else event.sender_display_name[:80]
    import_key = f"wa:{event.provider}:{event.external_message_id}"[:80]
    ref_dt = None
    if event.received_at_ist:
        try:
            ref_dt = datetime.fromisoformat(event.received_at_ist)
        except ValueError:
            ref_dt = None
    preview = orders.message(
        orders.Message(
            customer=customer_name,
            source=text[:1600],
            thread_id=thread.id if thread else None,
            import_key=import_key,
        ),
        db,
        event.workspace_id,
        reference_override=ref_dt,
        linked_customer_id=event.linked_customer_id,
    )
    event.linked_proposal_id = preview["id"]
    event.linked_thread_id = preview["thread_id"]
    event.processing_status = (
        "clarification_needed"
        if preview.get("duplicate") or preview.get("clarification_required")
        else "proposal_ready"
    )
    db.commit()


def process_event_background(event_id: str) -> None:
    for db in database.session():
        try:
            run_event_ai_extraction(db, event_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("WhatsApp background extraction failure=%s", type(exc).__name__)
            event = db.get(WhatsAppInboundEvent, event_id)
            if event:
                event.processing_status = "failed"
                db.commit()


def serialize_event(event: WhatsAppInboundEvent) -> dict:
    return {
        "id": event.id,
        "provider": event.provider,
        "external_message_id": event.external_message_id,
        "sender_phone_normalized": event.sender_phone_normalized,
        "sender_external_id": event.sender_external_id,
        "sender_display_name": event.sender_display_name,
        "message_type": event.message_type,
        "raw_text": event.raw_text,
        "transcript_text": event.transcript_text,
        "media_mime_type": event.media_mime_type,
        "media_local_path": event.media_local_path,
        "received_at_ist": event.received_at_ist,
        "processing_status": event.processing_status,
        "linked_customer_id": event.linked_customer_id,
        "linked_thread_id": event.linked_thread_id,
        "linked_proposal_id": event.linked_proposal_id,
        "created_at": event.created_at,
    }


def record_inbound_event(
    db: Session,
    *,
    shop: str,
    provider: Literal["meta_cloud_api", "chat_export", "waha_dev_bridge"],
    external_message_id: str,
    sender_phone_normalized: str | None,
    sender_external_id: str | None,
    sender_display_name: str,
    message_type: Literal["text", "audio", "image", "button", "interactive"],
    raw_text: str,
    transcript_text: str | None,
    media_mime_type: str | None,
    media_local_path: str | None,
    received_at_ist: str,
    processing_status: str,
) -> tuple[WhatsAppInboundEvent, bool]:
    existing = db.scalar(
        select(WhatsAppInboundEvent).where(
            WhatsAppInboundEvent.workspace_id == shop,
            WhatsAppInboundEvent.provider == provider,
            WhatsAppInboundEvent.external_message_id == external_message_id,
        )
    )
    if existing:
        return existing, True
    customer, thread = match_or_create_customer(
        db, shop, sender_phone_normalized, sender_external_id, sender_display_name
    )
    event = WhatsAppInboundEvent(
        id=str(uuid4()),
        workspace_id=shop,
        provider=provider,
        external_message_id=external_message_id[:128],
        sender_phone_normalized=sender_phone_normalized,
        sender_external_id=sender_external_id,
        sender_display_name=(sender_display_name or customer.name)[:120],
        message_type=message_type,
        raw_text=raw_text,
        transcript_text=transcript_text,
        media_mime_type=media_mime_type,
        media_local_path=media_local_path,
        received_at_ist=received_at_ist[:35],
        processing_status=processing_status,
        linked_customer_id=customer.id,
        linked_thread_id=thread.id,
    )
    db.add(event)
    try:
        db.commit()
        db.refresh(event)
        return event, False
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(WhatsAppInboundEvent).where(
                WhatsAppInboundEvent.workspace_id == shop,
                WhatsAppInboundEvent.provider == provider,
                WhatsAppInboundEvent.external_message_id == external_message_id,
            )
        )
        if existing:
            return existing, True
        raise


def verify_meta_signature(raw_body: bytes, signature_header: str | None, secret: str | None) -> None:
    if not secret:
        raise HTTPException(503, "WHATSAPP_APP_SECRET is not configured.")
    if not signature_header or not signature_header.startswith("sha256="):
        raise HTTPException(401, "Missing X-Hub-Signature-256 header.")
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, "sha256").hexdigest()
    if not hmac.compare_digest(expected, signature_header.strip()):
        raise HTTPException(403, "Invalid X-Hub-Signature-256 signature.")


def verify_waha_signature(
    raw_body: bytes,
    signature_header: str | None,
    algorithm_header: str | None,
    secret: str | None,
) -> None:
    if not secret:
        raise HTTPException(503, "WAHA_WEBHOOK_SECRET is not configured.")
    if algorithm_header and algorithm_header.strip().casefold() != "sha512":
        raise HTTPException(403, "WAHA webhook requires sha512 HMAC.")
    if not signature_header:
        raise HTTPException(401, "Missing X-Webhook-Hmac header.")
    provided = signature_header.strip()
    if provided.startswith("sha512="):
        provided = provided.split("=", 1)[1]
    expected = hmac.new(secret.encode("utf-8"), raw_body, "sha512").hexdigest()
    if not hmac.compare_digest(expected, provided.casefold()):
        raise HTTPException(403, "Invalid X-Webhook-Hmac signature.")


def ingest_meta_payload(
    db: Session,
    payload: dict,
    *,
    background_tasks: BackgroundTasks | None = None,
    target_workspace_id: str | None = None,
) -> dict:
    if payload.get("object") != "whatsapp_business_account":
        return {"status": "ignored", "events": []}
    ingested: list[dict] = []
    duplicates = 0
    statuses_logged = 0
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            if change.get("field") != "messages":
                continue
            value = change.get("value") or {}
            metadata = value.get("metadata") or {}
            phone_number_id = metadata.get("phone_number_id")
            for status_row in value.get("statuses") or []:
                statuses_logged += 1
                logger.info("wa_status id=%s state=%s", status_row.get("id"), status_row.get("status"))
            messages = value.get("messages") or []
            if not messages:
                continue
            shop = target_workspace_id or resolve_webhook_workspace(db, phone_number_id=phone_number_id)
            contacts_by_id = {}
            for contact in value.get("contacts") or []:
                profile_name = (contact.get("profile") or {}).get("name")
                for key in (contact.get("wa_id"), contact.get("user_id")):
                    if key:
                        contacts_by_id[str(key)] = profile_name
            for msg in messages:
                ext_id = str(msg.get("id") or "").strip()
                if not ext_id:
                    continue
                raw_from = msg.get("from")
                bsuid = normalize_external_id(msg.get("from_user_id") or msg.get("user_id"))
                phone_norm = normalize_indian_phone(raw_from)
                sender_ext = bsuid or (None if phone_norm else normalize_external_id(raw_from))
                display_name = (
                    contacts_by_id.get(str(raw_from or ""))
                    or contacts_by_id.get(str(bsuid or ""))
                    or phone_norm
                    or sender_ext
                    or "WhatsApp Customer"
                )
                msg_type = str(msg.get("type") or "text")
                if msg_type not in ("text", "audio", "image", "button", "interactive"):
                    msg_type = "text"
                raw_text = ""
                transcript_text = None
                media_mime = None
                media_path = None
                status_str = "queued"
                if msg_type == "text":
                    raw_text = str((msg.get("text") or {}).get("body") or "")
                elif msg_type == "button":
                    btn = msg.get("button") or {}
                    raw_text = str(btn.get("text") or btn.get("payload") or "")
                elif msg_type == "interactive":
                    inter = msg.get("interactive") or {}
                    reply = inter.get("button_reply") or inter.get("list_reply") or {}
                    raw_text = str(reply.get("title") or reply.get("id") or "")
                elif msg_type == "image":
                    raw_text = str((msg.get("image") or {}).get("caption") or "[Image attachment]")
                    media_mime = (msg.get("image") or {}).get("mime_type")
                elif msg_type == "audio":
                    audio_obj = msg.get("audio") or {}
                    media_id = audio_obj.get("id")
                    media_mime = str(audio_obj.get("mime_type") or "audio/ogg").split(";", 1)[0].strip().casefold()
                    if media_id and settings.whatsapp_access_token and settings.whatsapp_access_token.get_secret_value().strip():
                        try:
                            data, actual_mime = download_meta_audio(str(media_id))
                            media_mime = actual_mime
                            media_path = safe_media_save(shop, data, actual_mime)
                            transcript_text = transcribe_media_bytes(db, shop, data, actual_mime)
                            if transcript_text:
                                status_str = "transcribed"
                        except HTTPException as exc:
                            logger.warning("wa_media_skip id=%s detail=%s", ext_id, exc.detail)
                    raw_text = transcript_text or "[WhatsApp voice note]"

                event, is_dup = record_inbound_event(
                    db,
                    shop=shop,
                    provider="meta_cloud_api",
                    external_message_id=ext_id,
                    sender_phone_normalized=phone_norm,
                    sender_external_id=sender_ext,
                    sender_display_name=display_name,
                    message_type=msg_type,  # type: ignore[arg-type]
                    raw_text=raw_text,
                    transcript_text=transcript_text,
                    media_mime_type=media_mime,
                    media_local_path=media_path,
                    received_at_ist=ist_iso_from_timestamp(msg.get("timestamp")),
                    processing_status=status_str,
                )
                if is_dup:
                    duplicates += 1
                    continue
                if background_tasks is not None:
                    background_tasks.add_task(process_event_background, event.id)
                else:
                    run_event_ai_extraction(db, event.id)
                    db.refresh(event)
                ingested.append(serialize_event(event))
    return {
        "status": "ok",
        "ingested_count": len(ingested),
        "duplicates_ignored": duplicates,
        "statuses_logged": statuses_logged,
        "events": ingested,
    }


@whatsapp_webhook_router.get("/meta/webhook")
def verify_meta_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    configured = settings.whatsapp_verify_token.get_secret_value() if settings.whatsapp_verify_token else ""
    if (
        hub_mode == "subscribe"
        and configured
        and hub_verify_token is not None
        and hmac.compare_digest(hub_verify_token, configured)
    ):
        return Response(content=hub_challenge or "", media_type="text/plain", status_code=200)
    raise HTTPException(403, "Meta webhook verification failed.")


@whatsapp_webhook_router.post("/meta/webhook")
async def receive_meta_webhook(request: Request, db: Db, background_tasks: BackgroundTasks):
    raw_body = await request.body()
    secret = settings.whatsapp_app_secret.get_secret_value() if settings.whatsapp_app_secret else None
    verify_meta_signature(raw_body, request.headers.get("X-Hub-Signature-256"), secret)
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(400, "Invalid JSON payload.") from None
    return ingest_meta_payload(db, payload, background_tasks=background_tasks)


@whatsapp_webhook_router.post("/bridge/waha")
async def receive_waha_webhook(request: Request, db: Db, background_tasks: BackgroundTasks):
    if not settings.whatsapp_unofficial_bridge_enabled:
        raise HTTPException(403, "Unofficial WhatsApp bridge is disabled.")
    raw_body = await request.body()
    secret = settings.waha_webhook_secret.get_secret_value() if settings.waha_webhook_secret else None
    verify_waha_signature(
        raw_body,
        request.headers.get("X-Webhook-Hmac"),
        request.headers.get("X-Webhook-Hmac-Algorithm"),
        secret,
    )
    try:
        envelope = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(400, "Invalid WAHA JSON payload.") from None

    payload = envelope.get("payload") or {}
    if payload.get("fromMe") is True:
        return {"status": "ignored", "reason": "from_me"}
    ext_id = str(envelope.get("id") or payload.get("id") or "").strip()
    if not ext_id:
        raise HTTPException(422, "Missing WAHA event id.")
    session_name = envelope.get("session")
    shop = resolve_webhook_workspace(db, session_name=str(session_name) if session_name else None)
    raw_from = str(payload.get("from") or "")
    phone_norm = normalize_indian_phone(raw_from)
    sender_ext = normalize_external_id(raw_from) if raw_from.endswith("@lid") or not phone_norm else None
    notify_name = ((payload.get("_data") or {}).get("notifyName") or "").strip()
    display_name = notify_name or phone_norm or sender_ext or "WhatsApp Customer"
    body_text = str(payload.get("body") or "")
    has_media = bool(payload.get("hasMedia"))
    msg_type: Literal["text", "audio", "image", "button", "interactive"] = "audio" if has_media and "ogg" in str((payload.get("media") or {}).get("mimetype", "")).lower() else "text"

    event, is_dup = record_inbound_event(
        db,
        shop=shop,
        provider="waha_dev_bridge",
        external_message_id=ext_id,
        sender_phone_normalized=phone_norm,
        sender_external_id=sender_ext,
        sender_display_name=display_name,
        message_type=msg_type,
        raw_text=body_text or ("[WAHA media message]" if has_media else ""),
        transcript_text=None,
        media_mime_type=(payload.get("media") or {}).get("mimetype") if has_media else None,
        media_local_path=None,
        received_at_ist=ist_iso_from_timestamp(payload.get("timestamp") or envelope.get("timestamp")),
        processing_status="queued",
    )
    if is_dup:
        return {"status": "duplicate_ignored", "event": serialize_event(event)}
    background_tasks.add_task(process_event_background, event.id)
    return {"status": "ok", "event": serialize_event(event)}


def parse_whatsapp_chat_lines(raw_text: str) -> list[dict]:
    parsed: list[dict] = []
    for raw_line in raw_text.splitlines():
        line = DIRECTIONAL_MARKS_RE.sub("", raw_line).strip("\r")
        if not line.strip():
            if parsed:
                parsed[-1]["body"] += "\n"
            continue
        match = ANDROID_LINE_RE.match(line) or IOS_LINE_RE.match(line)
        if match:
            date_part, time_part, rest = match.groups()
            if ": " not in rest:
                continue
            sender, body = rest.split(": ", 1)
            if any(marker in body.casefold() for marker in SYSTEM_LINE_PATTERNS):
                continue
            parsed.append({
                "received_at_ist": parse_export_datetime(date_part, time_part),
                "sender": sender.strip(),
                "body": body.strip(),
            })
        elif parsed:
            parsed[-1]["body"] = (parsed[-1]["body"] + "\n" + line.strip()).strip()
    return [row for row in parsed if row["sender"] and row["body"]]


def extract_chat_export_archive(filename: str, content: bytes) -> tuple[str, dict[str, bytes]]:
    lower = (filename or "").casefold()
    if lower.endswith(".txt"):
        try:
            return content.decode("utf-8-sig"), {}
        except UnicodeDecodeError:
            raise HTTPException(422, "Chat export .txt file must be UTF-8 encoded.") from None
    if not lower.endswith(".zip") or not content.startswith(b"PK\x03\x04"):
        raise HTTPException(422, "Upload a valid WhatsApp .txt or .zip chat export.")
    attachments: dict[str, bytes] = {}
    chat_text: str | None = None
    total_uncompressed = 0
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            for info in archive.infolist():
                entry_path = PurePosixPath(info.filename.replace("\\", "/"))
                is_symlink = ((info.external_attr >> 16) & 0o170000) == 0o120000
                if (
                    entry_path.is_absolute()
                    or ".." in entry_path.parts
                    or ":" in info.filename
                    or is_symlink
                ):
                    raise HTTPException(422, "Unsafe archive path rejected.")
                if info.is_dir():
                    continue
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_EXPORT_UNCOMPRESSED_BYTES:
                    raise HTTPException(413, "Decompressed chat archive exceeds 50 MB limit.")
                raw_entry = archive.read(info)
                if len(raw_entry) > MAX_MEDIA_BYTES:
                    raise HTTPException(413, "Archive member exceeds 25 MB limit.")
                if entry_path.name.casefold().endswith(".txt") and chat_text is None:
                    try:
                        chat_text = raw_entry.decode("utf-8-sig")
                    except UnicodeDecodeError:
                        raise HTTPException(422, "Export text inside zip must be UTF-8.") from None
                elif entry_path.suffix.casefold() in {".opus", ".ogg", ".wav", ".webm", ".mp3", ".m4a"}:
                    attachments[entry_path.name] = raw_entry
    except BadZipFile:
        raise HTTPException(422, "Invalid WhatsApp zip archive.") from None
    if chat_text is None:
        raise HTTPException(422, "No WhatsApp chat .txt file found inside zip archive.")
    return chat_text, attachments


def extract_multipart_file(content_type: str, raw_body: bytes) -> tuple[str, bytes]:
    if not content_type.casefold().startswith("multipart/form-data"):
        raise HTTPException(422, "Upload must use multipart/form-data.")
    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1", errors="ignore")
    msg = BytesParser(policy=email_policy).parsebytes(header_bytes + raw_body)
    for part in msg.iter_parts():
        if part.get_param("name", header="content-disposition") == "file":
            filename = part.get_filename() or "chat.txt"
            payload = part.get_payload(decode=True)
            if payload is None:
                raise HTTPException(422, "Uploaded file is empty.")
            return filename, payload
    raise HTTPException(422, "Missing file upload field.")


@whatsapp_router.post("/import-chat")
async def import_whatsapp_chat(
    request: Request,
    db: Db,
    shop: orders.Shop,
):
    raw_body = await request.body()
    if len(raw_body) > MAX_MEDIA_BYTES + 1024 * 1024:
        raise HTTPException(413, "Chat export exceeds 25 MB limit.")
    filename, content = extract_multipart_file(request.headers.get("content-type", ""), raw_body)
    if len(content) > MAX_MEDIA_BYTES:
        raise HTTPException(413, "Chat export exceeds 25 MB limit.")
    chat_text, attachments = extract_chat_export_archive(filename, content)
    messages = parse_whatsapp_chat_lines(chat_text)
    if not messages:
        raise HTTPException(422, "No parseable WhatsApp messages found in export.")

    imported: list[dict] = []
    duplicates = 0
    for row in messages:
        body = row["body"]
        sender = row["sender"]
        received_at = row["received_at_ist"]
        ext_id = sha256(f"{received_at}|{sender}|{body}".encode()).hexdigest()[:40]
        msg_type: Literal["text", "audio", "image", "button", "interactive"] = "text"
        transcript_text = None
        media_mime = None
        media_path = None
        status_str = "queued"

        att_match = ATTACHMENT_RE.search(body)
        if att_match:
            att_name = (att_match.group(1) or att_match.group(2) or "").strip()
            msg_type = "audio"
            ext = Path(att_name).suffix.casefold()
            media_mime = {
                ".opus": "audio/ogg",
                ".ogg": "audio/ogg",
                ".wav": "audio/wav",
                ".webm": "audio/webm",
                ".mp3": "audio/mpeg",
                ".m4a": "audio/mp4",
            }.get(ext, "audio/ogg")
            if att_name in attachments:
                media_bytes = attachments[att_name]
                media_path = safe_media_save(shop, media_bytes, media_mime)
                transcript_text = transcribe_media_bytes(db, shop, media_bytes, media_mime)
                if transcript_text:
                    status_str = "transcribed"
        elif "<media omitted>" in body.casefold():
            msg_type = "image"

        phone_norm = normalize_indian_phone(sender)
        event, is_dup = record_inbound_event(
            db,
            shop=shop,
            provider="chat_export",
            external_message_id=ext_id,
            sender_phone_normalized=phone_norm,
            sender_external_id=None if phone_norm else f"export:{sender[:60]}",
            sender_display_name=sender,
            message_type=msg_type,
            raw_text=body,
            transcript_text=transcript_text,
            media_mime_type=media_mime,
            media_local_path=media_path,
            received_at_ist=received_at,
            processing_status=status_str,
        )
        if is_dup:
            duplicates += 1
        else:
            imported.append(serialize_event(event))

    return {
        "imported_count": len(imported),
        "duplicates_ignored": duplicates,
        "events": imported,
    }


@whatsapp_router.get("/events")
def list_whatsapp_events(
    db: Db,
    shop: orders.Shop,
    provider: str | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    stmt = (
        select(WhatsAppInboundEvent)
        .where(WhatsAppInboundEvent.workspace_id == shop)
        .order_by(WhatsAppInboundEvent.created_at.desc(), WhatsAppInboundEvent.id.desc())
    )
    if provider:
        stmt = stmt.where(WhatsAppInboundEvent.provider == provider)
    if status:
        stmt = stmt.where(WhatsAppInboundEvent.processing_status == status)
    return [serialize_event(row) for row in db.scalars(stmt.offset(offset).limit(limit))]


@whatsapp_router.post("/events/{event_id}/qumi")
def queue_qumi_voice(event_id: str, payload: qumi_bridge.ReviewedTranscript, db: Db, shop: orders.Shop):
    event = db.scalar(
        select(WhatsAppInboundEvent).where(
            WhatsAppInboundEvent.workspace_id == shop, WhatsAppInboundEvent.id == event_id
        )
    )
    if not event:
        raise HTTPException(404, "WhatsApp event unavailable.")
    original = {"audio": event.transcript_text, "text": event.raw_text}.get(event.message_type)
    if not original or not event.sender_phone_normalized:
        raise HTTPException(422, "Select text or a transcribed voice note with a known sender phone.")
    return qumi_bridge.forward(
        phone="+" + event.sender_phone_normalized,
        source_id=f"whatsapp:{event.provider}:{sha256(shop.encode()).hexdigest()[:12]}:{event.external_message_id}",
        transcript=payload.transcript,
        received_date=datetime.fromisoformat(event.received_at_ist).date(),
    )


@whatsapp_router.post("/events/{event_id}/analyze")
def analyze_whatsapp_event(event_id: str, db: Db, shop: orders.Shop):
    event = db.scalar(
        select(WhatsAppInboundEvent).where(
            WhatsAppInboundEvent.workspace_id == shop,
            WhatsAppInboundEvent.id == event_id,
        )
    )
    if not event:
        raise HTTPException(404, "WhatsApp event unavailable.")
    if event.linked_proposal_id:
        proposal = db.get(Proposal, event.linked_proposal_id)
        turn = db.get(Turn, event.linked_proposal_id)
        if proposal and turn:
            return {"event": serialize_event(event), "proposal": orders.preview(db, proposal, turn)}
    run_event_ai_extraction(db, event.id)
    db.refresh(event)
    proposal = db.get(Proposal, event.linked_proposal_id) if event.linked_proposal_id else None
    turn = db.get(Turn, event.linked_proposal_id) if event.linked_proposal_id else None
    return {
        "event": serialize_event(event),
        "proposal": orders.preview(db, proposal, turn) if proposal and turn else None,
    }


@whatsapp_router.get("/status")
def whatsapp_status(db: Db, shop: orders.Shop):
    channel = db.get(WorkspaceChannel, shop)
    events = list(
        db.scalars(
            select(WhatsAppInboundEvent).where(WhatsAppInboundEvent.workspace_id == shop)
        )
    )
    by_provider: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for row in events:
        by_provider[row.provider] = by_provider.get(row.provider, 0) + 1
        by_status[row.processing_status] = by_status.get(row.processing_status, 0) + 1
    return {
        "qumi_voice_bridge": qumi_bridge.enabled(),
        "meta_configured": bool(
            settings.whatsapp_verify_token
            and settings.whatsapp_verify_token.get_secret_value().strip()
            and settings.whatsapp_app_secret
            and settings.whatsapp_app_secret.get_secret_value().strip()
        ),
        "meta_access_token_configured": bool(
            settings.whatsapp_access_token
            and settings.whatsapp_access_token.get_secret_value().strip()
        ),
        "waha_bridge_enabled": settings.whatsapp_unofficial_bridge_enabled,
        "waha_secret_configured": bool(
            settings.waha_webhook_secret
            and settings.waha_webhook_secret.get_secret_value().strip()
        ),
        "bound_to_this_workspace": bool(channel and channel.webhook_active),
        "meta_phone_number_id": channel.meta_phone_number_id if channel else None,
        "meta_callback_path": "/api/integrations/whatsapp/meta/webhook",
        "waha_callback_path": "/api/integrations/whatsapp/bridge/waha",
        "cloudflared_command": "cloudflared tunnel --url http://127.0.0.1:8000",
        "total_events": len(events),
        "by_provider": by_provider,
        "by_status": by_status,
    }


class ChannelBind(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    meta_phone_number_id: str | None = Field(default=None, max_length=64)
    waha_session: str | None = Field(default="default", max_length=64)


@whatsapp_router.post("/bind")
def bind_workspace_channel(payload: ChannelBind, db: Db, shop: orders.Shop):
    channel = db.get(WorkspaceChannel, shop)
    if not channel:
        channel = WorkspaceChannel(workspace_id=shop)
        db.add(channel)
    channel.meta_phone_number_id = payload.meta_phone_number_id or settings.whatsapp_phone_number_id
    channel.waha_session = payload.waha_session
    channel.webhook_active = True
    channel.updated_at = finance.now()
    db.commit()
    return whatsapp_status(db, shop)


class LocalDevWebhookTest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer_name: str = Field(default="Meera (Local Dev Test)", min_length=1, max_length=80)
    sender_phone: str = Field(default="919880012345", min_length=4, max_length=40)
    message_text: str = Field(
        default="1 kg eggless chocolate cake kal shaam 5 baje chahiye",
        min_length=1,
        max_length=1200,
    )


@whatsapp_router.post("/test-webhook")
def test_local_signed_webhook(payload: LocalDevWebhookTest, db: Db, shop: orders.Shop):
    if settings.app_env == "production":
        raise HTTPException(403, "Local dev webhook test is disabled in production.")
    # Always exercise genuine HMAC-SHA256 verification over serialized raw bytes.
    configured = settings.whatsapp_app_secret.get_secret_value() if settings.whatsapp_app_secret else ""
    signing_secret = configured or "local-dev-ephemeral-hmac-key"
    wamid = f"wamid.LOCAL_DEV_{uuid4().hex[:16]}"
    envelope = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "LOCAL_DEV_WABA",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": settings.whatsapp_phone_number_id or "local-dev"},
                            "contacts": [{"profile": {"name": payload.customer_name}, "wa_id": payload.sender_phone}],
                            "messages": [
                                {
                                    "from": payload.sender_phone,
                                    "id": wamid,
                                    "timestamp": str(int(finance.now().timestamp())),
                                    "type": "text",
                                    "text": {"body": payload.message_text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    raw_bytes = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    sig = "sha256=" + hmac.new(signing_secret.encode("utf-8"), raw_bytes, "sha256").hexdigest()
    verify_meta_signature(raw_bytes, sig, signing_secret)
    verified_payload = json.loads(raw_bytes.decode("utf-8"))
    return {
        "local_dev_test": True,
        "hmac_verified": True,
        **ingest_meta_payload(db, verified_payload, target_workspace_id=shop),
    }
