"""Add Razorpay payment ledger metadata and idempotent webhook event log."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "payments",
        sa.Column(
            "provider",
            sa.String(length=24),
            server_default="OWNER_MANUAL_RECEIPT",
            nullable=False,
        ),
    )
    op.add_column(
        "payments", sa.Column("razorpay_order_id", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "payments",
        sa.Column("razorpay_payment_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "payments",
        sa.Column("razorpay_payment_link_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "payments",
        sa.Column("razorpay_payment_link_url", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "payments",
        sa.Column("currency", sa.String(length=8), server_default="INR", nullable=False),
    )
    op.add_column(
        "payments",
        sa.Column(
            "payment_status",
            sa.String(length=24),
            server_default="created",
            nullable=False,
        ),
    )
    op.add_column(
        "payments",
        sa.Column(
            "verification_method",
            sa.String(length=24),
            server_default="owner_manual",
            nullable=False,
        ),
    )
    op.create_index(
        "uq_payments_razorpay_payment_id",
        "payments",
        ["razorpay_payment_id"],
        unique=True,
    )
    op.create_index(
        "ix_payments_workspace_order",
        "payments",
        ["workspace_id", "order_id"],
        unique=False,
    )
    op.create_index(
        "ix_payments_rzp_order_id", "payments", ["razorpay_order_id"], unique=False
    )
    op.create_index(
        "ix_payments_rzp_link_id", "payments", ["razorpay_payment_link_id"], unique=False
    )

    op.add_column(
        "refunds",
        sa.Column(
            "provider",
            sa.String(length=24),
            server_default="OWNER_MANUAL_RECEIPT",
            nullable=False,
        ),
    )
    op.add_column(
        "refunds",
        sa.Column("razorpay_refund_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "refunds", sa.Column("payment_id", sa.String(length=36), nullable=True)
    )
    op.add_column(
        "refunds",
        sa.Column(
            "status", sa.String(length=24), server_default="processed", nullable=False
        ),
    )
    op.create_index(
        "uq_refunds_razorpay_refund_id",
        "refunds",
        ["razorpay_refund_id"],
        unique=True,
    )

    op.create_table(
        "payment_webhook_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("event_id", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("razorpay_payment_id", sa.String(length=64), nullable=True),
        sa.Column("razorpay_order_id", sa.String(length=64), nullable=True),
        sa.Column("razorpay_payment_link_id", sa.String(length=64), nullable=True),
        sa.Column("signature_verified", sa.Boolean(), nullable=False),
        sa.Column("processing_outcome", sa.String(length=40), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", name="uq_payment_webhook_events_event_id"),
    )
    op.create_index(
        op.f("ix_payment_webhook_events_workspace_id"),
        "payment_webhook_events",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_payment_webhook_events_payment_id",
        "payment_webhook_events",
        ["razorpay_payment_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_payment_webhook_events_payment_id", table_name="payment_webhook_events"
    )
    op.drop_index(
        op.f("ix_payment_webhook_events_workspace_id"),
        table_name="payment_webhook_events",
    )
    op.drop_table("payment_webhook_events")

    op.drop_index("uq_refunds_razorpay_refund_id", table_name="refunds")
    op.drop_column("refunds", "status")
    op.drop_column("refunds", "payment_id")
    op.drop_column("refunds", "razorpay_refund_id")
    op.drop_column("refunds", "provider")

    op.drop_index("ix_payments_rzp_link_id", table_name="payments")
    op.drop_index("ix_payments_rzp_order_id", table_name="payments")
    op.drop_index("ix_payments_workspace_order", table_name="payments")
    op.drop_index("uq_payments_razorpay_payment_id", table_name="payments")
    op.drop_column("payments", "verification_method")
    op.drop_column("payments", "payment_status")
    op.drop_column("payments", "currency")
    op.drop_column("payments", "razorpay_payment_link_url")
    op.drop_column("payments", "razorpay_payment_link_id")
    op.drop_column("payments", "razorpay_payment_id")
    op.drop_column("payments", "razorpay_order_id")
    op.drop_column("payments", "provider")
