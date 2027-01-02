from base64 import b64decode
from binascii import Error
from datetime import UTC, date, datetime
from difflib import SequenceMatcher
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from time import time
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import finance, qumi_bridge, qumi_drafts, voice, wispr
from backend.assistant import answer, promise_issues
from backend.config import settings
from backend.conversations import (
    Conversation,
    has_payment_claim_signal,
    interpret_turn,
    is_confirmation_enquiry,
)
from backend.database import session
from backend.interpretation import IST, Details, get_last_diagnostic, interpret
from backend.inventory import (
    impact,
    lock_workspace,
    record,
    replay,
    reserve,
    seed_stock,
    settle,
    stock_rows,
)
from backend.languages import CLARIFY, Language, comparison_text, language_hint
from backend.limits import charge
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
    Reservation,
    Thread,
    Turn,
    WhatsAppInboundEvent,
    Workspace,
    WorkspaceChannel,
)
from backend.pickup import pickup_window, resolve_pickup
from backend.providers import InvalidOutput, Unavailable
from backend.review import (
    active_orders,
    apply_conversation,
    find_context_orders,
    frozen_items,
    get_draft_meta,
    pending_orders,
    quote,
    review_target,
    set_draft_meta,
)
from backend.sample import EXTRA, seed_week
from backend.voice import Audio, r5_status, transcribe

Db = Annotated[Session, Depends(session)]
LIFETIME = 7 * 86400
CATALOGUE = [
    ("cake-1", "Eggless chocolate cake · 1 kg", 80000),
    ("cake-15", "Eggless chocolate cake · 1.5 kg", 120000),
    ("cupcake", "Chocolate cupcake", 8000),
    ("brownie", "Classic brownie", 8000),
]


def owner_authenticated(authorization: str) -> bool:
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "basic" or not settings.owner_access_password:
        return False
    try:
        credentials = b64decode(value, validate=True)
    except (Error, ValueError):
        return False
    expected = ("owner:" + settings.owner_access_password.get_secret_value()).encode()
    return compare_digest(credentials, expected)


def protect_write(request: Request):
    if settings.app_env == "production":
        charge(request)
    if request.method == "GET":
        return
    if (
        request.headers.get("x-vyaparflow") != "1"
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise HTTPException(403, "Request origin rejected")


router = APIRouter(prefix="/api", dependencies=[Depends(protect_write)])


def owner(request: Request, db: Db, vf_session: str | None = Cookie(None)):
    if vf_session:
        record = db.get(OwnerSession, sha256(vf_session.encode()).hexdigest())
        if record and record.expires_at > time():
            if settings.app_env == "production" and request.scope["route"].path in (
                "/api/messages", "/api/qumi/messages", "/api/voice/transcribe",
            ):
                charge(request, record.workspace_id)
            return record.workspace_id
    raise HTTPException(401, "Start a sample bakery to continue")


Shop = Annotated[str, Depends(owner)]


@router.post("/demo/sessions", status_code=201)
def create_session(db: Db, response: Response, sample_week: bool = False):
    token = token_urlsafe(32)
    shop = str(uuid4())
    db.add(
        Workspace(
            id=shop, name="Whisk & Bloom", timezone="Asia/Kolkata", currency="INR"
        )
    )
    db.flush()
    db.add(
        OwnerSession(
            token_hash=sha256(token.encode()).hexdigest(),
            workspace_id=shop,
            expires_at=int(time()) + LIFETIME,
        )
    )
    db.add_all(
        Product(workspace_id=shop, sku=sku, name=name, price_paise=price)
        for sku, name, price in CATALOGUE + EXTRA
    )
    db.flush()
    seed_stock(db, shop)
    if sample_week:
        seed_week(db, shop)
    db.commit()
    response.set_cookie(
        "vf_session",
        token,
        httponly=True,
        samesite="strict",
        secure=settings.app_env == "production",
        max_age=LIFETIME,
        path="/api",
    )
    return {"name": "Whisk & Bloom", "sample_week": sample_week}


class DemoResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    confirm: Literal["RESET_DEMO_WORKSPACE"]
    sample_week: bool = True


@router.post("/demo/reset")
def reset_demo_workspace(payload: DemoResetRequest, db: Db, shop: Shop):
    if settings.app_env == "production":
        raise HTTPException(403, "Demo workspace reset is disabled in production.")
    lock_workspace(db, shop)
    for model in (
        PaymentWebhookEvent,
        WhatsAppInboundEvent,
        WorkspaceChannel,
        Customer,
        Refund,
        Payment,
        Reservation,
        Action,
        Order,
        Turn,
        Proposal,
        Thread,
        Recipe,
        Ingredient,
        Product,
    ):
        db.query(model).filter(model.workspace_id == shop).delete(synchronize_session=False)
    db.flush()
    db.add_all(
        Product(workspace_id=shop, sku=sku, name=name, price_paise=price)
        for sku, name, price in CATALOGUE + EXTRA
    )
    db.flush()
    seed_stock(db, shop)
    if payload.sample_week:
        seed_week(db, shop)
    db.commit()
    return {"status": "reset", "sample_week": payload.sample_week}


def preview(db: Session, proposal: Proposal, turn: Turn):
    from backend.guardian import evaluate_guardian
    from backend.review import order_snapshot

    items = turn.items
    qumi = (turn.qumi_proposal or {}).get("proposal", turn.qumi_proposal)
    capacity = None
    if items and proposal.pickup:
        capacity = finance.capacity(db, proposal.workspace_id, proposal.pickup, items, turn.target_id)
    total = (
        sum(item["quantity"] * item["unit_paise"] for item in items) if items else None
    )
    if not items and proposal.unit_paise and proposal.quantity:
        total = proposal.unit_paise * proposal.quantity
    stock_info = (
        impact(db, proposal.workspace_id, items, turn.target_id, capacity)
        if items
        else None
    )
    guardian_flags = evaluate_guardian(db, proposal, turn, stock_info, capacity, total)
    meta = get_draft_meta(turn)
    matched_order = meta.get("matched_order")
    if turn.target_id and turn.intent in ("cancel", "change"):
        target = db.get(Order, turn.target_id)
        if target and target.workspace_id == proposal.workspace_id:
            matched_order = order_snapshot(db, proposal.workspace_id, target)
    unresolved_ambiguity = (
        any(f["code"] in ("AMBIGUOUS_QUANTITY", "AMBIGUOUS_DATETIME") for f in guardian_flags)
        and not (proposal.sku and proposal.quantity and proposal.pickup)
        and turn.intent in ("order", "change", "unclear")
    )
    clarification = bool(turn.question or turn.duplicate or unresolved_ambiguity)
    reply_draft = meta.get("reply_draft")
    if reply_draft is None and turn.question and turn.intent in ("order", "unclear", "change") and (
        not items or not proposal.pickup
    ):
        reply_draft = CLARIFY.get(turn.language or language_hint(proposal.source))
    if reply_draft is None and turn.intent == "cancel":
        reply_draft = "Please confirm whether you want to cancel this order. We’ll review the payment and stock first."
    return {
        "id": proposal.id,
        "version": proposal.version,
        "customer": proposal.customer,
        "source": proposal.source,
        "qumi_proposal": qumi,
        "summary_en": qumi["summary_en"] if qumi else None,
        "sku": proposal.sku,
        "quantity": proposal.quantity,
        "pickup": proposal.pickup,
        "notes": proposal.notes,
        "mode": proposal.mode,
        "total_paise": total,
        "thread_id": turn.thread_id,
        "items": items,
        "intent": turn.intent,
        "question": turn.question,
        "clarification_required": clarification,
        "clarification_code": "CLARIFICATION_REQUIRED" if clarification else None,
        "guardian_flags": guardian_flags,
        "reply_draft": reply_draft,
        "duplicate": turn.duplicate,
        "evidence": turn.evidence,
        "target_id": turn.target_id,
        "base_revision": turn.base_revision,
        "capacity": capacity,
        "stock": stock_info,
        "claim_amount_paise": meta.get("claim_amount_paise"),
        "claim_candidates": meta.get("claim_candidates") or [],
        "matched_order": matched_order,
        "enquiry_kind": meta.get("enquiry_kind"),
        "multi_intent": bool(meta.get("multi_intent")),
        "secondary_intents": meta.get("secondary_intents") or [],
        "no_op": bool(meta.get("no_op")),
        "ai_diagnostic": meta.get("ai_diagnostic"),
    }


def receipt(db: Session, order: Order, thread_id: str, balance=None):
    return {
        "id": order.id,
        "order_number": order.order_number,
        "customer": order.customer,
        "product": order.product,
        "pickup": order.pickup,
        "quantity": order.quantity,
        "notes": order.notes,
        "total_paise": order.total_paise,
        "status": order.stage,
        "account": balance
        or finance.accounts(db, order.workspace_id, [order])[order.id],
        "thread_id": thread_id,
        "revision": order.revision,
        "items": order.items or [],
    }


@router.get("/bakery")
def bakery(db: Db, shop: Shop):
    from backend.catalogue_crm import build_catalogue_view

    orders = db.execute(
        select(Order, Turn.thread_id)
        .join(Turn, Turn.proposal_id == Order.proposal_id)
        .where(Order.workspace_id == shop)
        .order_by(Order.pickup, Order.id)
    ).all()
    balances = finance.accounts(db, shop, [order for order, _ in orders])
    drafts = db.execute(
        select(Proposal, Turn)
        .join(Turn, Turn.proposal_id == Proposal.id)
        .where(Proposal.workspace_id == shop, Proposal.status == "draft")
        .order_by(Proposal.created_at.desc(), Proposal.id)
    )
    stock_snapshot = stock(db, shop)
    catalogue_rows, catalogue_summary = build_catalogue_view(db, shop, stock_snapshot)
    pickup_load = {}
    for order, _ in orders:
        if order.stage != "cancelled":
            hour = order.pickup[:13]
            pickup_load[hour] = pickup_load.get(hour, 0) + sum(
                line["quantity"] * finance.slot_units(line) for line in frozen_items(db, order)
            )
    return {
        "catalogue": catalogue_rows,
        "catalogue_summary": catalogue_summary,
        "orders": [
            receipt(db, order, thread_id, balances[order.id])
            for order, thread_id in orders
        ],
        "drafts": [preview(db, draft, turn) for draft, turn in drafts],
        "threads": inbox(db, shop),
        "stock": stock_snapshot,
        "pickup_limit": finance.PICKUP_LIMIT,
        "pickup_load": pickup_load,
        "can_reset": settings.app_env != "production",
        "local_payment_links": settings.app_env != "production",
        "evaluator": settings.hosted_profile == "evaluator",
        "qumi_enabled": bool(settings.gemini_api_key),
        "speech_provider": None if settings.hosted_profile == "evaluator" else voice.provider_label(),
        "speech_status": r5_status(),
        "minimum_notice": settings.minimum_pickup_notice_minutes,
        "history": history(db, shop),
        "day": finance.reports(db, shop, finance.local_day(finance.now()), 1)[0],
    }


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer: str = Field(min_length=1, max_length=80)
    source: str = Field(min_length=1, max_length=1600)
    thread_id: str | None = Field(default=None, max_length=36)
    import_key: str | None = Field(default=None, min_length=1, max_length=80)
    review_as: Literal["cancel", "claim"] | None = None
    language: Language | None = None


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sku: str = Field(min_length=1, max_length=24)
    quantity: int = Field(ge=1, le=100)


class Edit(Details):
    version: int = Field(ge=1)
    items: list[Item] | None = Field(default=None, min_length=1, max_length=4)
    target_id: str | None = Field(default=None, max_length=36)
    separate_order: bool = False


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(ge=1)
    action: Literal["approve", "reject"]


@router.get("/inbox")
def inbox(db: Db, shop: Shop):
    rows = db.execute(
        select(Proposal, Turn)
        .join(Turn, Turn.proposal_id == Proposal.id)
        .where(Proposal.workspace_id == shop)
        .order_by(Proposal.created_at.desc(), Proposal.id.desc())
    )
    threads = {}
    for proposal, turn in rows:
        thread = threads.setdefault(
            turn.thread_id,
            {
                "id": turn.thread_id,
                "customer": proposal.customer,
                "messages": [],
                "waiting": False,
            },
        )
        thread["messages"].append(
            {
                "id": proposal.id,
                "source": proposal.source,
                "status": proposal.status,
                "question": turn.question,
                "intent": turn.intent,
                "created_at": proposal.created_at,
            }
        )
        if proposal.status == "draft":
            thread["waiting"] = True
    return list(threads.values())


def find_proposal(db: Session, shop: str, proposal_id: str):
    proposal = db.scalar(
        select(Proposal).where(
            Proposal.workspace_id == shop, Proposal.id == proposal_id
        )
    )
    if not proposal:
        raise HTTPException(404, "Proposal unavailable")
    return proposal


def change(db: Session, proposal: Proposal, version: int, **values):
    result = db.execute(
        update(Proposal)
        .where(
            Proposal.workspace_id == proposal.workspace_id,
            Proposal.id == proposal.id,
            Proposal.version == version,
            Proposal.status == "draft",
        )
        .values(**values, version=version + 1)
    )
    if result.rowcount != 1:
        raise HTTPException(409, "This proposal changed. Reload and review it again.")


def prior_import(db: Session, shop: str, payload: Message):
    if not payload.import_key:
        return None
    row = db.execute(
        select(Proposal, Turn)
        .join(Turn, Turn.proposal_id == Proposal.id)
        .where(Turn.workspace_id == shop, Turn.import_key == payload.import_key)
    ).one_or_none()
    if row:
        proposal, turn = row
        if (
            ((turn.qumi_proposal or {}).get("request_hash") !=
             (qumi_drafts.request_digest(payload.proposal) if isinstance(payload, QumiRequest) else None))
            or proposal.source != payload.source
            or turn.language != payload.language
            or proposal.customer != payload.customer
            or (payload.thread_id and payload.thread_id != turn.thread_id)
            or (
                payload.review_as is not None
                and payload.review_as
                != ("claim" if turn.intent == "reported" else turn.intent)
            )
        ):
            raise HTTPException(409, "Import key already used for a different message")
        return preview(db, proposal, turn)
    return None


@router.get("/catalog")
def qumi_catalog(db: Db, shop: Shop):
    products = db.scalars(select(Product).where(Product.workspace_id == shop))
    return qumi_drafts.catalog({p.sku: p for p in products}, finance.now())


class QumiRequest(Message):
    import_key: str = Field(min_length=1, max_length=80)
    proposal: dict | None = None


@router.post("/qumi/messages", status_code=201)
def qumi_message(payload: QumiRequest, db: Db, shop: Shop):
    if payload.review_as:
        raise HTTPException(422, "Use message review for payment claims and manual cancellations.")
    enquiry = is_confirmation_enquiry(payload.source)
    claim = has_payment_claim_signal(payload.source)
    if enquiry or claim:
        if payload.proposal is not None:
            raise HTTPException(422, "Use message review for enquiries and payment claims.")
        return message(
            Message(**payload.model_dump(exclude={"proposal"})), db, shop,
            routed_intent="enquiry" if enquiry else "claim",
        )
    return message(payload, db, shop)


@router.post("/messages", status_code=201)
def intake(payload: Message, db: Db, shop: Shop):
    return message(payload, db, shop)


def message(
    payload: Message,
    db: Db,
    shop: Shop,
    *,
    reference_override: datetime | None = None,
    linked_customer_id: str | None = None,
    routed_intent: Literal["enquiry", "claim"] | None = None,
):
    if payload.review_as and not payload.thread_id:
        raise HTTPException(422, "Choose a conversation for this request.")
    qumi = isinstance(payload, QumiRequest)
    previous = prior_import(db, shop, payload)
    if previous:
        return previous
    thread_id = payload.thread_id or str(uuid4())
    if payload.thread_id:
        thread = db.get(Thread, thread_id)
        if (
            not thread
            or thread.workspace_id != shop
            or thread.customer != payload.customer
        ):
            raise HTTPException(404, "Conversation unavailable")
    else:
        db.add(Thread(id=thread_id, customer=payload.customer, workspace_id=shop))
    reference = reference_override or finance.now()
    proposal = Proposal(
        id=str(uuid4()),
        workspace_id=shop,
        source=payload.source,
        customer=payload.customer,
        status="draft",
        mode="manual",
        notes="",
        version=1,
        created_at=datetime.now(UTC),
    )
    turn = Turn(
        proposal_id=proposal.id,
        workspace_id=shop,
        thread_id=thread_id,
        import_key=payload.import_key,
        language=payload.language,
        intent="order",
    )
    db.add(proposal)
    db.flush()
    if qumi:
        products = {p.sku: p for p in db.scalars(select(Product).where(Product.workspace_id == shop))}
        active = active_orders(db, turn)
        earlier = db.scalars(
            select(Proposal.source).join(Turn, Turn.proposal_id == Proposal.id)
            .where(Turn.workspace_id == shop, Turn.thread_id == thread_id)
        )
        normalized = " ".join(comparison_text(payload.source).casefold().split())
        turn.duplicate = any(SequenceMatcher(
            None, " ".join(comparison_text(text).casefold().split()), normalized
        ).ratio() >= 0.94 for text in earlier)
        try:
            values = qumi_drafts.prepare(
                db, proposal, turn, products, active, reference, payload.language, payload.proposal,
            )
        except HTTPException as exc:
            if payload.proposal is not None or exc.status_code not in (422, 503):
                raise
            turn.question = "Extraction unavailable. Check the original message and enter the details."
            turn.intent = "unclear" if active else "order"
            set_draft_meta(proposal, turn, ai_diagnostic=get_last_diagnostic())
            values = {}
        except ValueError as exc:
            turn.question = str(exc)[:250]
            turn.intent = "unclear"
            turn.qumi_proposal = qumi_drafts.clarification(turn.question, qumi_drafts.catalog(products, reference))
            values = {}
        turn.qumi_proposal = {
            "request_hash": qumi_drafts.request_digest(payload.proposal),
            "proposal": turn.qumi_proposal,
        }
        for field, value in values.items():
            setattr(proposal, field, value)
    db.add(turn)
    if payload.review_as or routed_intent:
        trusted_orders, trusted_corroborated = find_context_orders(
            db, shop, turn, payload.customer, payload.source, reference,
            linked_customer_id=linked_customer_id,
        )
        apply_conversation(
            db, proposal, turn,
            Conversation(
                intent=payload.review_as or routed_intent, lines=[], pickup=None, time_quote=None, notes=None
            ),
            {p.sku: p for p in db.scalars(select(Product).where(Product.workspace_id == shop))}, [],
            reference=reference,
            trusted_orders=trusted_orders,
            trusted_corroborated=trusted_corroborated,
            ai_used=False,
        )
        db.commit()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        previous = prior_import(db, shop, payload)
        if previous:
            return previous
        raise
    if payload.review_as or qumi or routed_intent:
        return preview(db, proposal, turn)
    products = {
        p.sku: p
        for p in db.scalars(select(Product).where(Product.workspace_id == shop))
    }
    catalogue = {sku: product.name for sku, product in products.items()}
    values = {}
    if payload.thread_id or payload.import_key or payload.language:
        earlier = list(
            db.scalars(
                select(Proposal)
                .join(Turn, Turn.proposal_id == Proposal.id)
                .where(
                    Turn.workspace_id == shop,
                    Turn.thread_id == thread_id,
                    Proposal.id != proposal.id,
                )
                .order_by(Proposal.created_at.desc(), Proposal.id.desc())
                .limit(5)
            )
        )
        active = active_orders(db, turn)
        pending = pending_orders(db, turn)
        trusted_orders, trusted_corroborated = find_context_orders(
            db, shop, turn, payload.customer, payload.source, reference,
            linked_customer_id=linked_customer_id,
        )
        context_source = active if active else (trusted_orders if trusted_corroborated else [])
        context = [
            {
                "items": frozen_items(db, order),
                "pickup": order.pickup,
                "notes": order.notes,
                "status": order.stage,
            }
            for order in context_source
        ]
        if len(pending) == 1 and not active:
            prior, prior_turn = pending[0]
            prior_id, prior_version = prior.id, prior.version
            context.append({"items": prior_turn.items, "pickup": prior.pickup, "notes": prior.notes, "pending": True})
        db.commit()
        normalized = " ".join(comparison_text(payload.source).casefold().split())
        if any(
            SequenceMatcher(
                None, " ".join(comparison_text(item.source).casefold().split()), normalized
            ).ratio()
            >= 0.94
            for item in earlier
        ):
            turn.duplicate = True
        result = interpret_turn(
            payload.source, catalogue, context, [item.source for item in earlier], reference, payload.language,
        )
        diag = get_last_diagnostic()
        if result is not None:
            set_draft_meta(proposal, turn, ai_diagnostic=diag)
        if result and result.intent == "change" and active and pending:
            turn.intent = "unclear"
            turn.question = "Which order should change? This conversation has a confirmed order and a pending draft."
        elif result and result.intent == "change" and len(pending) == 1 and not turn.duplicate:
            lock_workspace(db, shop)
            db.refresh(prior)
            db.refresh(prior_turn)
            current = pending_orders(db, turn)
            if active_orders(db, turn) or len(current) != 1 or current[0][0].id != prior_id or prior.version != prior_version:
                turn.intent = "unclear"
                turn.question = "The earlier draft changed. Please review the current order or draft."
            else:
                values = apply_conversation(
                    db, proposal, turn, result, products, [], reference=reference, pending=current[0],
                    trusted_orders=trusted_orders, trusted_corroborated=trusted_corroborated, ai_used=True,
                )
                if values and not turn.question:
                    change(db, prior, prior_version, status="rejected")
                    prior_turn.intent = "superseded"
                    prior_turn.question = "Replaced by a newer request."
                    turn.intent = "order"
        elif result:
            previous = next(
                (
                    (old, old_turn)
                    for old in earlier
                    if old.status == "draft"
                    and (old_turn := db.get(Turn, old.id)).target_id
                    and old_turn.items
                    and not old_turn.question
                    and not old_turn.duplicate
                ),
                None,
            )
            values = apply_conversation(
                db, proposal, turn, result, products, active, previous, reference,
                trusted_orders=trusted_orders, trusted_corroborated=trusted_corroborated, ai_used=True,
            )
            if turn.target_id and values and turn.intent in ("order", "change") and not turn.duplicate and not turn.question:
                for old in earlier:
                    old_turn = db.get(Turn, old.id)
                    if old.status == "draft" and old_turn.target_id == turn.target_id and old_turn.intent in ("order", "change"):
                        change(db, old, old.version, status="rejected")
                        old_turn.intent = "superseded"
                        old_turn.question = "Replaced by a newer request."
        else:
            set_draft_meta(proposal, turn, ai_diagnostic=diag)
            if active:
                turn.intent = "unclear"
                turn.question = "Is this a new order or a change to an existing pickup?"
            elif not pending:
                resolved = resolve_pickup(payload.source, reference, settings.minimum_pickup_notice_minutes)
                if resolved.value:
                    values = {"pickup": resolved.value}
                    turn.evidence = {"pickup": {"message_id": proposal.id, "quote": resolved.quote}}
    else:
        # Preserve the original single-message API for existing clients.
        db.commit()
        extracted = interpret(payload.source, catalogue)
        if extracted:
            product = products.get(extracted.sku)
            values = {
                **extracted.model_dump(exclude={"intent"}),
                "mode": "ai",
                "unit_paise": product.price_paise if product else None,
            }
            if product and extracted.quantity:
                turn.items = [quote(product, extracted.quantity)]
    if values or turn.question or turn.duplicate:
        change(db, proposal, 1, **values)
        db.commit()
        db.refresh(proposal)
    elif isinstance(turn.receipt, dict):
        db.commit()
    return preview(db, proposal, turn)


@router.patch("/proposals/{proposal_id}")
def edit(proposal_id: str, payload: Edit, db: Db, shop: Shop):
    proposal = find_proposal(db, shop, proposal_id)
    turn = db.get(Turn, proposal.id)
    if turn.intent in ("cancel", "claim", "enquiry"):
        raise HTTPException(422, "This message needs a reply, not an order")
    if payload.target_id and payload.separate_order:
        raise HTTPException(422, "Choose either a new order or a change")
    if turn.duplicate and not (payload.separate_order or payload.target_id):
        raise HTTPException(
            409, "Confirm that this is a separate order or select the existing order"
        )
    if turn.intent in ("change", "unclear") and not (
        turn.target_id or payload.target_id or payload.separate_order
    ):
        raise HTTPException(
            409, "Choose the order to change or confirm a separate order"
        )
    if payload.separate_order:
        if turn.target_id:
            raise HTTPException(409, "This proposal is already linked to an order")
        turn.intent = "order"
    target = (
        review_target(db, turn, payload.target_id or turn.target_id)
        if payload.target_id or turn.target_id
        else None
    )
    previous = (
        {line["sku"]: line for line in frozen_items(db, target)} if target else {}
    )
    lines = payload.items or (
        [Item(sku=payload.sku, quantity=payload.quantity)]
        if payload.sku and payload.quantity
        else []
    )
    if len({line.sku for line in lines}) != len(lines):
        raise HTTPException(422, "Each product can appear only once")
    if payload.items and (
        payload.sku != lines[0].sku or payload.quantity != lines[0].quantity
    ):
        raise HTTPException(422, "First item does not match the reviewed details")
    items = []
    for line in lines:
        product = db.get(Product, (shop, line.sku))
        if not product:
            raise HTTPException(422, "Choose a catalogue item")
        old = previous.get(line.sku)
        items.append(
            old
            if old and old["quantity"] == line.quantity
            else quote(product, line.quantity)
        )
    if payload.sku and not db.get(Product, (shop, payload.sku)):
        raise HTTPException(422, "Choose a catalogue item")
    if target and not items:
        raise HTTPException(422, "Removing the last item requires cancellation review")
    evidence = dict(turn.evidence)
    changed_fields = {
        field
        for field in ("pickup", "notes")
        if getattr(payload, field) != getattr(proposal, field)
    }
    before = {item["sku"]: item for item in turn.items}
    after = {item["sku"]: item for item in items}
    changed_fields.update(
        "item:" + sku
        for sku in before.keys() | after.keys()
        if before.get(sku) != after.get(sku)
    )
    for field in changed_fields:
        evidence[field] = {"owner_edit": True, "message_id": proposal.id}
    turn.evidence = evidence
    turn.items = items
    turn.duplicate = False
    turn.question = (
        None
        if items and payload.pickup
        else "Please confirm the items and pickup time."
    )
    change(
        db,
        proposal,
        payload.version,
        sku=payload.sku,
        quantity=payload.quantity,
        notes=payload.notes,
        pickup=payload.pickup,
        unit_paise=items[0]["unit_paise"] if items else None,
    )
    db.commit()
    db.refresh(proposal)
    return preview(db, proposal, turn)


@router.post("/proposals/{proposal_id}/decision")
def decide(proposal_id: str, payload: Decision, db: Db, shop: Shop):
    lock_workspace(db, shop)
    proposal = find_proposal(db, shop, proposal_id)
    turn = db.get(Turn, proposal.id)
    if (
        proposal.status == "approved"
        and payload.action == "approve"
        and proposal.version == payload.version + 1
    ):
        if turn.receipt:
            return turn.receipt
        original = db.scalar(
            select(Order).where(
                Order.workspace_id == shop, Order.proposal_id == proposal_id
            )
        )
        return receipt(db, original, turn.thread_id)
    if payload.action == "reject":
        change(db, proposal, payload.version, status="rejected")
        db.commit()
        return {"status": "rejected"}
    if proposal.status != "draft" or proposal.version != payload.version:
        raise HTTPException(409, "This proposal changed. Reload and review it again.")
    if turn.duplicate or turn.question or turn.intent not in ("order", "change"):
        raise HTTPException(422, "Resolve the outstanding question before approving")
    if not (proposal.sku and proposal.quantity and proposal.pickup):
        raise HTTPException(422, "Choose an item, quantity and pickup time first")
    chosen_pickup = datetime.fromisoformat(proposal.pickup).replace(tzinfo=IST)
    window = pickup_window(chosen_pickup, datetime.now(IST), settings.minimum_pickup_notice_minutes)
    if window == "past":
        raise HTTPException(422, "Choose a future pickup time in India")
    if window == "too_soon":
        raise HTTPException(422, "Choose a pickup time with enough preparation notice")
    target = review_target(db, turn, turn.target_id) if turn.target_id else None
    if target and target.stage != "confirmed":
        raise HTTPException(409, "Only an unstarted order can be changed.")
    items = turn.items
    if not items:
        product = db.get(Product, (shop, proposal.sku))
        items = [quote(product, proposal.quantity)]
        if product.price_paise != proposal.unit_paise:
            raise HTTPException(409, "Price changed. Review the new price.")
    existing = frozen_items(db, target) if target else []
    for item in items:
        product = db.get(Product, (shop, item["sku"]), with_for_update=True)
        if not product or (
            item not in existing and (not product.active or product.price_paise != item["unit_paise"])
        ):
            raise HTTPException(
                409, "Price changed. Save the details and review the new price."
            )
    if finance.capacity(db, shop, proposal.pickup, items, turn.target_id)["blocked"]:
        raise HTTPException(409, "Pickup hour is full. Review the schedule.")
    change(db, proposal, payload.version, status="approved")
    values = {
        "quantity": items[0]["quantity"],
        "product": items[0]["product"],
        "pickup": proposal.pickup,
        "notes": proposal.notes,
        "items": items,
        "total_paise": sum(item["quantity"] * item["unit_paise"] for item in items),
    }
    if target:
        result = db.execute(
            update(Order)
            .where(
                Order.workspace_id == shop,
                Order.id == target.id,
                Order.revision == turn.base_revision,
            )
            .values(**values, revision=turn.base_revision + 1)
        )
        if result.rowcount != 1:
            raise HTTPException(
                409, "The order has changed. Review the latest version."
            )
        db.refresh(target)
        order = target
    else:
        order = Order(
            id=str(uuid4()),
            workspace_id=shop,
            proposal_id=proposal.id,
            customer=proposal.customer,
            revision=1,
            **values,
        )
        db.add(order)
    db.flush()
    reserve(db, order)
    turn.receipt = receipt(db, order, turn.thread_id)
    record(
        db,
        shop,
        order.id,
        "approval:" + proposal_id,
        "change" if target else "approve",
        {"version": payload.version},
        turn.receipt,
    )
    db.commit()
    return turn.receipt


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    request_key: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


class Movement(Operation):
    ingredient: str = Field(max_length=32)
    adjustment: int = Field(ge=-100000, le=100000)
    reason: str = Field(min_length=1, max_length=150)


class Stage(Operation):
    revision: int = Field(ge=1)
    action: Literal["prepare", "cancel", "ready", "fulfil"]
    acknowledge_consumption: bool = False
    message_id: str | None = Field(default=None, max_length=36)


@router.get("/stock")
def stock(db: Db, shop: Shop):
    requirements = dict(db.execute(
        select(Recipe.ingredient, func.max(Recipe.amount))
        .where(Recipe.workspace_id == shop)
        .group_by(Recipe.ingredient)
    ).all())
    return [
        {
            "name": item.name,
            "unit": item.unit,
            "on_hand": item.on_hand,
            "reserved": item.reserved,
            "available": item.on_hand - item.reserved,
            "low_stock": item.on_hand - item.reserved < requirements.get(item.name, 0),
        }
        for item in stock_rows(db, shop).values()
    ]


@router.post("/stock/movements")
def movement(payload: Movement, db: Db, shop: Shop):
    lock_workspace(db, shop)
    data = payload.model_dump()
    prior = replay(db, shop, None, payload.request_key, "stock", data)
    if prior:
        return prior
    row = stock_rows(db, shop, lock=True).get(payload.ingredient)
    if not row or payload.adjustment == 0:
        raise HTTPException(422, "Choose an ingredient and a nonzero adjustment.")
    if row.on_hand + payload.adjustment < row.reserved:
        raise HTTPException(409, "Adjustment would remove reserved stock.")
    row.on_hand += payload.adjustment
    result = {"name": row.name, "on_hand": row.on_hand, "reserved": row.reserved}
    record(db, shop, None, payload.request_key, "stock", data, result)
    db.commit()
    return result


@router.post("/orders/{order_id}/stage")
def stage(order_id: str, payload: Stage, db: Db, shop: Shop):
    lock_workspace(db, shop)
    data = payload.model_dump(exclude_none=True)
    prior = replay(db, shop, order_id, payload.request_key, payload.action, data)
    if prior:
        return prior
    order = db.scalar(
        select(Order)
        .where(Order.workspace_id == shop, Order.id == order_id)
        .with_for_update()
    )
    if not order:
        raise HTTPException(404, "Order unavailable")
    if order.revision != payload.revision:
        raise HTTPException(409, "Order changed. Review the latest version.")
    thread_id = db.get(Turn, order.proposal_id).thread_id
    if payload.message_id:
        source = find_proposal(db, shop, payload.message_id)
        turn = db.get(Turn, source.id)
        if (
            payload.action != "cancel"
            or turn.intent != "cancel"
            or turn.thread_id != thread_id
            or (turn.target_id is not None and turn.target_id != order.id)
            or (turn.base_revision is not None and turn.base_revision != order.revision)
        ):
            raise HTTPException(422, "Choose a cancellation request in this conversation.")
        change(db, source, source.version, status="approved")
        turn.question = None
    consumed = []
    if order.stage == "confirmed" and payload.action in ("prepare", "cancel"):
        consumed = settle(db, order, consume=payload.action == "prepare")
    elif order.stage in ("preparing", "ready") and payload.action == "cancel":
        if not payload.acknowledge_consumption:
            raise HTTPException(
                409, "Review cancellation. Used ingredients will not be restored."
            )
    elif (order.stage, payload.action) not in (
        ("preparing", "ready"),
        ("ready", "fulfil"),
    ):
        raise HTTPException(
            409, "This action is unavailable for the current order stage."
        )
    order.stage = {
        "prepare": "preparing",
        "cancel": "cancelled",
        "ready": "ready",
        "fulfil": "fulfilled",
    }[payload.action]
    order.revision += 1
    result = receipt(db, order, thread_id)
    if consumed:
        result["consumed"] = consumed
    record(db, shop, order.id, payload.request_key, payload.action, data, result, at=finance.now())
    db.commit()
    return result


@router.get("/history")
def history(db: Db, shop: Shop, limit: int = 200, offset: int = 0):
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    actions = db.scalars(
        select(Action)
        .where(Action.workspace_id == shop)
        .order_by(Action.created_at.desc(), Action.id)
        .offset(offset)
        .limit(limit)
    )
    return [
        {
            "kind": action.kind,
            "order_id": action.order_id,
            "at": action.created_at,
            "outcome": action.outcome,
        }
        for action in actions
    ]


class Claim(Operation):
    amount_paise: int = Field(ge=1, le=100000000)
    reference: str = Field(min_length=1, max_length=80)
    message_id: str | None = Field(default=None, max_length=36)


class Verification(Operation):
    action: Literal["verify", "reject"]
    revision: int = Field(ge=1)


class RefundRequest(Operation):
    amount_paise: int = Field(ge=1, le=100000000)
    revision: int = Field(ge=1)


def payment_order(db: Session, shop: str, order_id: str):
    order = db.scalar(
        select(Order)
        .where(Order.workspace_id == shop, Order.id == order_id)
        .with_for_update()
    )
    if not order:
        raise HTTPException(404, "Order unavailable")
    return order


@router.post("/orders/{order_id}/claims", status_code=201)
def report_claim(order_id: str, payload: Claim, db: Db, shop: Shop):
    lock_workspace(db, shop)
    data = payload.model_dump()
    previous = replay(db, shop, order_id, payload.request_key, "claim", data)
    if previous:
        return previous
    order = payment_order(db, shop, order_id)
    if order.stage == "cancelled":
        raise HTTPException(409, "Cancelled orders cannot receive new claims.")
    ref = payload.reference.casefold()
    if db.scalar(
        select(Payment).where(Payment.workspace_id == shop, Payment.reference == ref)
    ):
        raise HTTPException(409, "This payment reference has already been recorded.")
    if payload.message_id:
        source = find_proposal(db, shop, payload.message_id)
        turn = db.get(Turn, source.id)
        order_thread = db.get(Turn, order.proposal_id).thread_id
        if turn.intent != "claim" or (
            turn.thread_id != order_thread and turn.target_id != order.id
        ):
            raise HTTPException(422, "Choose a payment claim in this conversation.")
        change(db, source, source.version, status="approved")
        turn.intent = "reported"
        turn.question = None
    payment = Payment(
        id=str(uuid4()),
        workspace_id=shop,
        order_id=order_id,
        reference=ref,
        amount_paise=payload.amount_paise,
        status="reported",
        reported_at=finance.now(),
        provider="OWNER_MANUAL_RECEIPT",
        currency="INR",
        payment_status="reported",
        verification_method="owner_manual",
    )
    db.add(payment)
    result = {
        "id": payment.id,
        "status": payment.status,
        "amount_paise": payment.amount_paise,
    }
    record(db, shop, order_id, payload.request_key, "claim", data, result)
    db.commit()
    return result


@router.post("/orders/{order_id}/claims/{payment_id}/decision")
def verify_claim(
    order_id: str, payment_id: str, payload: Verification, db: Db, shop: Shop
):
    lock_workspace(db, shop)
    data = {**payload.model_dump(), "payment_id": payment_id}
    previous = replay(db, shop, order_id, payload.request_key, payload.action, data)
    if previous:
        return previous
    order = payment_order(db, shop, order_id)
    payment = db.scalar(
        select(Payment).where(
            Payment.workspace_id == shop,
            Payment.id == payment_id,
            Payment.order_id == order_id,
        )
    )
    if not payment:
        raise HTTPException(404, "Claim unavailable")
    if (
        order.revision != payload.revision
        or payment.status != "reported"
        or (payment.provider or "OWNER_MANUAL_RECEIPT") != "OWNER_MANUAL_RECEIPT"
    ):
        raise HTTPException(409, "Review the latest order and claim status.")
    payment.status = "verified" if payload.action == "verify" else "rejected"
    payment.payment_status = "captured" if payment.status == "verified" else "failed"
    payment.verification_method = "owner_manual"
    if payment.status == "verified":
        payment.verified_at = finance.now()
    order.revision += 1
    db.flush()
    result = receipt(db, order, db.get(Turn, order.proposal_id).thread_id)
    record(db, shop, order_id, payload.request_key, payload.action, data, result)
    db.commit()
    return result


@router.post("/orders/{order_id}/refunds")
def refund(order_id: str, payload: RefundRequest, db: Db, shop: Shop):
    lock_workspace(db, shop)
    data = payload.model_dump()
    previous = replay(db, shop, order_id, payload.request_key, "refund", data)
    if previous:
        return previous
    order = payment_order(db, shop, order_id)
    balance = finance.accounts(db, shop, [order])[order.id]
    if (
        order.revision != payload.revision
        or payload.amount_paise > balance["refund_due_paise"]
    ):
        raise HTTPException(409, "Review the current refund obligation.")
    db.add(
        Refund(
            id=str(uuid4()),
            workspace_id=shop,
            order_id=order.id,
            amount_paise=payload.amount_paise,
            recorded_at=finance.now(),
        )
    )
    order.revision += 1
    db.flush()
    result = receipt(db, order, db.get(Turn, order.proposal_id).thread_id)
    record(db, shop, order_id, payload.request_key, "refund", data, result)
    db.commit()
    return result


@router.get("/day")
def day_report(db: Db, shop: Shop, business_date: date | None = None):
    return finance.reports(
        db, shop, business_date or finance.local_day(finance.now()), 1
    )[0]


@router.get("/week")
def week_report(db: Db, shop: Shop, business_date: date | None = None):
    return finance.reports(
        db, shop, business_date or finance.local_day(finance.now()), 7
    )


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=500)


class ReviewedRecording(qumi_bridge.ReviewedTranscript):
    phone: str = Field(min_length=7, max_length=32)
    recording_id: UUID = Field(strict=False)
    recorded_at: AwareDatetime = Field(strict=False)


@router.get("/voice/qumi")
def qumi_voice_status(shop: Shop):
    return {"enabled": qumi_bridge.enabled()}


@router.post("/voice/qumi")
def queue_qumi_recording(payload: ReviewedRecording, shop: Shop):
    return qumi_bridge.forward(
        phone=payload.phone,
        source_id=f"recording:{shop}:{payload.recording_id}",
        transcript=payload.transcript,
        received_date=payload.recorded_at.astimezone(IST).date(),
    )


voice_stream_router = APIRouter(prefix="/api")


@voice_stream_router.websocket("/voice/stream")
async def voice_stream(socket: WebSocket, db: Db):
    if settings.hosted_profile == "owner" and not owner_authenticated(socket.headers.get("authorization", "")):
        await socket.close(code=1008)
        return
    origin = socket.headers.get("origin")
    if origin not in {f"http://{socket.headers.get('host')}", f"https://{socket.headers.get('host')}"}:
        await socket.close(code=1008)
        return
    if not voice.streaming_enabled():
        await socket.close(code=1008)
        return
    language = socket.query_params.get("language", "auto")
    token = socket.cookies.get("vf_session")
    if not token or not voice.valid_hint(language):
        await socket.close(code=1008)
        return
    owner_session = db.get(OwnerSession, sha256(token.encode()).hexdigest())
    if not owner_session or owner_session.expires_at <= time():
        await socket.close(code=1008)
        return
    names = list(db.scalars(select(Product.name).where(Product.workspace_id == owner_session.workspace_id)))
    db.close()
    await socket.accept()
    try:
        await wispr.relay(socket, language, voice.dictionary_terms(names), voice.wispr_result)
    except WebSocketDisconnect:
        return
    except (Unavailable, InvalidOutput, ValidationError):
        await socket.send_json({"type": "error", "message": "Wispr Flow streaming ended. Retry or enter text."})
    await socket.close()


@router.post("/voice/check")
def check_transcript(payload: voice.Transcript, shop: Shop):
    return voice.inspect_transcript_guardrails(payload.transcript)


@router.post("/voice/transcribe")
def transcribe_audio(payload: Audio, db: Db, shop: Shop):
    catalogue_names = list(db.scalars(select(Product.name).where(Product.workspace_id == shop)))
    return transcribe(payload, catalogue_names)


class ReplyCheck(Question):
    order_id: str | None = Field(default=None, max_length=36)
    revision: int | None = Field(default=None, ge=1)
    outstanding_paise: int | None = Field(default=None, ge=0)


@router.post("/questions")
def questions(payload: Question, db: Db, shop: Shop):
    return answer(db, shop, payload.text)


@router.post("/replies/check")
def check_reply(payload: ReplyCheck, db: Db, shop: Shop):
    order = payment_order(db, shop, payload.order_id) if payload.order_id else None
    account = finance.accounts(db, shop, [order])[order.id] if order else {}
    if (
        payload.revision is not None
        and (not order or order.revision != payload.revision)
    ) or (
        payload.outstanding_paise is not None
        and account.get("outstanding_paise") != payload.outstanding_paise
    ):
        raise HTTPException(
            409, "This order or balance changed. Reload to check the latest details."
        )
    issues = promise_issues(
        payload.text,
        order,
        account.get("verified_paise", 0),
        account.get("refunded_paise", 0),
    )
    return {"issues": issues}


class Preference(Operation):
    note: str = Field(min_length=1, max_length=150)


@router.post("/threads/{thread_id}/preference")
def save_preference(thread_id: str, payload: Preference, db: Db, shop: Shop):
    lock_workspace(db, shop)
    thread = db.get(Thread, thread_id)
    if not thread or thread.workspace_id != shop:
        raise HTTPException(404, "Conversation unavailable")
    data = {"thread_id": thread_id, **payload.model_dump()}
    prior = replay(db, shop, None, payload.request_key, "preference", data)
    if prior:
        return prior
    result = {"thread_id": thread_id, "customer": thread.customer, "note": payload.note}
    record(db, shop, None, payload.request_key, "preference", data, result)
    db.commit()
    return result


class Acknowledgement(Operation):
    revision: int = Field(ge=1)


@router.post("/orders/{order_id}/acknowledge")
def acknowledge(order_id: str, payload: Acknowledgement, db: Db, shop: Shop):
    lock_workspace(db, shop)
    data = payload.model_dump()
    prior = replay(db, shop, order_id, payload.request_key, "acknowledge", data)
    if prior:
        return prior
    order = payment_order(db, shop, order_id)
    if order.revision != payload.revision:
        raise HTTPException(409, "Review the latest kitchen slip.")
    result = {"customer": order.customer, "revision": order.revision}
    record(db, shop, order_id, payload.request_key, "acknowledge", data, result)
    db.commit()
    return result
