from datetime import datetime
from secrets import randbelow

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class RequestBudget(Base):
    __tablename__ = "request_budgets"

    bucket: Mapped[str] = mapped_column(String(96), primary_key=True)
    expires_at: Mapped[int] = mapped_column(index=True)
    used: Mapped[int]


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OwnerSession(Base):
    __tablename__ = "owner_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"))
    expires_at: Mapped[int]


class Product(Base):
    __tablename__ = "products"
    dish_id: Mapped[int] = mapped_column(default=lambda: randbelow(2_147_483_647) + 1)

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id"), primary_key=True
    )
    sku: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    price_paise: Mapped[int]
    category: Mapped[str] = mapped_column(
        String(40), default="General", server_default="General"
    )
    description: Mapped[str] = mapped_column(
        String(400), default="", server_default=""
    )
    lead_time_hours: Mapped[int] = mapped_column(default=12, server_default="12")
    prep_notes: Mapped[str] = mapped_column(
        String(300), default="", server_default=""
    )
    variants_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    allergen_matrix_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    customization_options_json: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )
    active: Mapped[bool] = mapped_column(default=True, server_default=sa_true())
    __table_args__ = (
        Index("uq_products_dish_id", "workspace_id", "dish_id", unique=True),
        CheckConstraint("price_paise > 0", name="positive_price"),)


class Proposal(Base):
    __tablename__ = "proposals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    source: Mapped[str] = mapped_column(String(1600))
    customer: Mapped[str] = mapped_column(String(80))
    sku: Mapped[str | None] = mapped_column(String(24))
    quantity: Mapped[int | None]
    pickup: Mapped[str | None] = mapped_column(String(25))
    notes: Mapped[str] = mapped_column(String(250))
    unit_paise: Mapped[int | None]
    version: Mapped[int]
    status: Mapped[str] = mapped_column(String(12))
    mode: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("workspace_id", "id"),
        ForeignKeyConstraint(
            ["workspace_id", "sku"], ["products.workspace_id", "products.sku"]
        ),
        CheckConstraint("quantity BETWEEN 1 AND 100", name="valid_quantity"),
        CheckConstraint(
            "status IN ('draft','approved','rejected')", name="proposal_status"
        ),
        Index(
            "ix_proposals_workspace_status_created",
            "workspace_id",
            "status",
            "created_at",
        ),
    )


class Order(Base):
    __tablename__ = "orders"
    order_number: Mapped[int] = mapped_column(default=lambda: randbelow(2_147_483_647) + 1)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    proposal_id: Mapped[str] = mapped_column(String(36), unique=True)
    customer: Mapped[str] = mapped_column(String(80))
    product: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[int]
    pickup: Mapped[str] = mapped_column(String(25))
    notes: Mapped[str] = mapped_column(String(250))
    total_paise: Mapped[int]
    revision: Mapped[int] = mapped_column(server_default="1")
    stage: Mapped[str] = mapped_column(String(16), server_default="confirmed")
    items: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        Index("uq_orders_order_number", "workspace_id", "order_number", unique=True),
        Index("uq_order_workspace_id", "workspace_id", "id", unique=True),
        ForeignKeyConstraint(
            ["workspace_id", "proposal_id"], ["proposals.workspace_id", "proposals.id"]
        ),
        CheckConstraint(
            "quantity BETWEEN 1 AND 100 AND total_paise > 0", name="order_values"
        ),
        Index("ix_orders_workspace_stage_pickup", "workspace_id", "stage", "pickup"),
    )


class Thread(Base):
    __tablename__ = "threads"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    customer: Mapped[str] = mapped_column(String(80))
    __table_args__ = (UniqueConstraint("workspace_id", "id"),)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), index=True)
    order_id: Mapped[str] = mapped_column(String(36))
    reference: Mapped[str] = mapped_column(String(80))
    amount_paise: Mapped[int]
    status: Mapped[str] = mapped_column(String(12))
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider: Mapped[str] = mapped_column(
        String(24), default="OWNER_MANUAL_RECEIPT", server_default="OWNER_MANUAL_RECEIPT"
    )
    razorpay_order_id: Mapped[str | None] = mapped_column(String(64), default=None)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), default=None)
    razorpay_payment_link_id: Mapped[str | None] = mapped_column(String(64), default=None)
    razorpay_payment_link_url: Mapped[str | None] = mapped_column(String(255), default=None)
    currency: Mapped[str] = mapped_column(String(8), default="INR", server_default="INR")
    payment_status: Mapped[str] = mapped_column(
        String(24), default="created", server_default="created"
    )
    verification_method: Mapped[str] = mapped_column(
        String(24), default="owner_manual", server_default="owner_manual"
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"]
        ),
        UniqueConstraint("workspace_id", "reference"),
        CheckConstraint("amount_paise > 0", name="positive_payment"),
        CheckConstraint(
            "status IN ('reported','verified','rejected')", name="payment_status"
        ),
        Index("uq_payments_razorpay_payment_id", "razorpay_payment_id", unique=True),
        Index("ix_payments_workspace_order", "workspace_id", "order_id"),
        Index("ix_payments_rzp_order_id", "razorpay_order_id"),
        Index("ix_payments_rzp_link_id", "razorpay_payment_link_id"),
    )


class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), index=True)
    order_id: Mapped[str] = mapped_column(String(36))
    amount_paise: Mapped[int]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provider: Mapped[str] = mapped_column(
        String(24), default="OWNER_MANUAL_RECEIPT", server_default="OWNER_MANUAL_RECEIPT"
    )
    razorpay_refund_id: Mapped[str | None] = mapped_column(String(64), default=None)
    payment_id: Mapped[str | None] = mapped_column(String(36), default=None)
    status: Mapped[str] = mapped_column(
        String(24), default="processed", server_default="processed"
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"]
        ),
        CheckConstraint("amount_paise > 0", name="positive_refund"),
        Index("uq_refunds_razorpay_refund_id", "razorpay_refund_id", unique=True),
    )


class Ingredient(Base):
    __tablename__ = "ingredients"
    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    unit: Mapped[str] = mapped_column(String(8))
    on_hand: Mapped[int]
    reserved: Mapped[int] = mapped_column(default=0)
    __table_args__ = (
        CheckConstraint("on_hand >= reserved AND reserved >= 0", name="valid_stock"),
    )


class Recipe(Base):
    __tablename__ = "recipes"
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sku: Mapped[str] = mapped_column(String(24), primary_key=True)
    ingredient: Mapped[str] = mapped_column(String(32), primary_key=True)
    amount: Mapped[int]
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "sku"], ["products.workspace_id", "products.sku"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "ingredient"],
            ["ingredients.workspace_id", "ingredients.name"],
        ),
        CheckConstraint("amount > 0", name="positive_recipe"),
    )


class Reservation(Base):
    __tablename__ = "reservations"
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ingredient: Mapped[str] = mapped_column(String(32), primary_key=True)
    amount: Mapped[int]
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "ingredient"],
            ["ingredients.workspace_id", "ingredients.name"],
        ),
        CheckConstraint("amount > 0", name="positive_reservation"),
    )


class Action(Base):
    __tablename__ = "actions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    order_id: Mapped[str | None] = mapped_column(String(36))
    request_key: Mapped[str] = mapped_column(String(96))
    kind: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict] = mapped_column(JSON)
    outcome: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_key"),
        ForeignKeyConstraint(
            ["workspace_id", "order_id"], ["orders.workspace_id", "orders.id"]
        ),
        Index("ix_actions_workspace_created", "workspace_id", "created_at"),
    )


class Turn(Base):
    __tablename__ = "turns"
    proposal_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36))
    thread_id: Mapped[str] = mapped_column(String(36), index=True)
    import_key: Mapped[str | None] = mapped_column(String(80))
    language: Mapped[str | None] = mapped_column(String(8))
    target_id: Mapped[str | None] = mapped_column(String(36))
    base_revision: Mapped[int | None]
    intent: Mapped[str] = mapped_column(String(16))
    question: Mapped[str | None] = mapped_column(String(300))
    duplicate: Mapped[bool] = mapped_column(default=False)
    items: Mapped[list] = mapped_column(JSON, default=list)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    receipt: Mapped[dict | None] = mapped_column(JSON)
    qumi_proposal: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "proposal_id"], ["proposals.workspace_id", "proposals.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "thread_id"], ["threads.workspace_id", "threads.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "target_id"], ["orders.workspace_id", "orders.id"]
        ),
        UniqueConstraint("workspace_id", "import_key"),
    )


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    phone_normalized: Mapped[str | None] = mapped_column(String(20))
    external_id: Mapped[str | None] = mapped_column(String(120))
    dietary_notes: Mapped[str] = mapped_column(String(250), default="")
    allergen_notes: Mapped[str] = mapped_column(String(250), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("workspace_id", "id"),
        Index("ix_customers_workspace_phone", "workspace_id", "phone_normalized"),
        Index("ix_customers_workspace_external", "workspace_id", "external_id"),
    )


class WorkspaceChannel(Base):
    __tablename__ = "workspace_channels"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id"), primary_key=True
    )
    meta_phone_number_id: Mapped[str | None] = mapped_column(String(64))
    waha_session: Mapped[str | None] = mapped_column(String(64))
    webhook_active: Mapped[bool] = mapped_column(default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class WhatsAppInboundEvent(Base):
    __tablename__ = "whatsapp_inbound_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    provider: Mapped[str] = mapped_column(String(24))
    external_message_id: Mapped[str] = mapped_column(String(128))
    sender_phone_normalized: Mapped[str | None] = mapped_column(String(20))
    sender_external_id: Mapped[str | None] = mapped_column(String(120))
    sender_display_name: Mapped[str] = mapped_column(String(120))
    message_type: Mapped[str] = mapped_column(String(16))
    raw_text: Mapped[str] = mapped_column(Text, default="")
    transcript_text: Mapped[str | None] = mapped_column(Text)
    media_mime_type: Mapped[str | None] = mapped_column(String(64))
    media_local_path: Mapped[str | None] = mapped_column(String(255))
    received_at_ist: Mapped[str] = mapped_column(String(35))
    processing_status: Mapped[str] = mapped_column(String(24))
    linked_customer_id: Mapped[str | None] = mapped_column(String(36))
    linked_thread_id: Mapped[str | None] = mapped_column(String(36))
    linked_proposal_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider", "external_message_id"),
        ForeignKeyConstraint(
            ["workspace_id", "linked_customer_id"],
            ["customers.workspace_id", "customers.id"],
        ),
        ForeignKeyConstraint(
            ["workspace_id", "linked_thread_id"],
            ["threads.workspace_id", "threads.id"],
        ),
        ForeignKeyConstraint(
            ["workspace_id", "linked_proposal_id"],
            ["proposals.workspace_id", "proposals.id"],
        ),
        CheckConstraint(
            "provider IN ('meta_cloud_api','chat_export','waha_dev_bridge')",
            name="wa_provider",
        ),
        CheckConstraint(
            "processing_status IN ('queued','transcribed','proposal_ready','clarification_needed','duplicate_ignored','failed')",
            name="wa_status",
        ),
        Index("ix_wa_events_workspace_status", "workspace_id", "processing_status"),
    )


class PaymentWebhookEvent(Base):
    __tablename__ = "payment_webhook_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(
        ForeignKey("workspaces.id"), index=True
    )
    event_id: Mapped[str] = mapped_column(String(120))
    event_type: Mapped[str] = mapped_column(String(64))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64))
    razorpay_order_id: Mapped[str | None] = mapped_column(String(64))
    razorpay_payment_link_id: Mapped[str | None] = mapped_column(String(64))
    signature_verified: Mapped[bool] = mapped_column(default=True)
    processing_outcome: Mapped[str] = mapped_column(String(40))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_payment_webhook_events_event_id"),
        Index("ix_payment_webhook_events_payment_id", "razorpay_payment_id"),
    )
